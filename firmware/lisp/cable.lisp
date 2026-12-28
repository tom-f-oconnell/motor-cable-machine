; Constant-force cable mode for the cmdrive board or a ready-made VESC (VESC firmware, LispBM).
;
; STATUS: a starting point written from the VESC LispBM documentation. It has not been run
; on hardware. Everything above the "start" line near the end is run by the tests in the
; LispBM interpreter on a PC (make lispbm, then make test), with stand-ins for the motor.
; Try it first with the motor clamped down and a force of a few newtons.
;
; Load it with VESC Tool: VESC Dev Tools > Lisp > Upload, then "Stream" to watch (print ...).
;
; Motor settings this script relies on (Motor Settings > Additional Info):
;   wheel diameter = drum groove diameter + one cord diameter, gear ratio = 1,
;   motor poles = 46 (23 pole pairs), so (get-speed) is cable speed in m/s and
;   (get-dist) is cable length in m.
; Sign convention: positive current winds the cable IN. If your motor winds the other way,
; tick "Invert Motor Direction" in the motor settings; do not change signs here.

(def drum-r 0.0415)     ; m, drum radius to the centre of the cord (80 mm drum, 3 mm cord)
; kt and drag-n are measured with a scale in the cord: type "cal" in tools/scale_relay.py
(def kt 0.795)          ; N m per amp. First guess for yours: 1.5 * 23 * flux linkage (Wb) from motor detection
(def f-max 1112.0)      ; N, 250 lbf
(def f-idle 20.0)       ; N kept on the cord while armed, so it never goes slack on the drum
(def v-in-max 1.2)      ; m/s, fastest the cord is reeled in: a released handle must not whip
(def v-band 0.5)        ; m/s over which the reel-in force fades to zero above v-in-max
(def drag-n 14.0)       ; N of motor drag felt at the cord
(def v-eps 0.03)        ; m/s, speed over which the drag correction changes sign
(def soft-zone 0.05)    ; m of travel over which the force fades in from the parked position
(def x-max 2.0)         ; m, do not let more cord out than this (keeps the dead wraps on the drum)

; Force feedback from a scale between the cord and the handle (a Tindeq Progressor or anything that
; speaks its Bluetooth protocol; tools/scale_relay.py passes its readings on). The motor's force is
; corrected, slowly and within limits, until the scale reads the setting. Without readings the
; script works as before. model/scale_loop.py is the same arithmetic in Python, with the reasons
; for these numbers.
(def trim-ki 5.0)       ; 1/s: the correction closes this share of the error each second
(def trim-max 0.25)     ; the correction never changes the motor's force by more than this share
(def trim-gate 0.4)     ; a reading further than this share from the setting is not believed
(def trim-f-min 30.0)   ; N: below this the scale is ignored
(def trim-v-max 0.3)    ; m/s: above this cord speed the correction is held where it is
(def scale-timeout 0.25) ; s without a reading before the scale counts as gone
(def scale-decay 2.0)   ; s over which the correction then fades away

(def f-set 0.0)         ; N, the "weight" (written by the app)
(def armed 0)           ; 1 = apply force
(def home 0.0)          ; (get-dist) at the parked position
(def trim-on 1)         ; 1 = use the scale when it is sending
(def f-meas 0.0)        ; N, the scale's last reading
(def have-meas 0)       ; 1 once a reading has arrived
(def t-meas 0)          ; when it arrived
(def trim 0.0)          ; the correction, as a share of the force
(def cal-on 0)          ; 1 = calibrating: the plain force, without the drag correction or the scale's
(def t-step 0)          ; when the control loop last ran

; Something that is not a number comes out as lo
(defun clamp (x lo hi) (if (> x lo) (if (< x hi) x hi) lo))

; A number from a packet is used only if it is one, and of a sensible size
(defun finite (x) (and (> x -1.0e9) (< x 1.0e9)))

; The clock, in one place so that the tests can stand in for it
(defun now () (systime))
(defun age (t0) (secs-since t0))

; Cable paid out from the parked position, and its speed (positive = being pulled out)
(defun cable-out () (- home (get-dist)))
(defun speed-out () (- 0.0 (get-speed)))

; Share of the force left when the cord is being reeled in too fast
(defun reel-limit (v-out) (clamp (- 1.0 (/ (- (- 0.0 v-out) v-in-max) v-band)) 0.0 1.0))

; Motor force that makes the user feel f at the handle
(defun motor-force (f v-out) {
    (var drag (* drag-n (clamp (/ v-out v-eps) -1.0 1.0)))      ; drag helps the motor on the way out
    (* (reel-limit v-out) (- f drag))
})

(defun scale-fresh () (and (= have-meas 1) (< (age t-meas) scale-timeout)))

; One step of the correction. f is the force wanted at the handle (never below f-idle), held is t
; while the script is deliberately giving something else (reel-in limit, end of the stroke).
(defun trim-step (f v-out held dt)
    (if (and (= trim-on 1) (scale-fresh))
        (if (and (>= f trim-f-min) (< (abs v-out) trim-v-max) (not held)
                 (< (abs (- f-meas f)) (* trim-gate f)))
            (def trim (clamp (+ trim (* trim-ki dt (/ (- f f-meas) f))) (- 0.0 trim-max) trim-max))
            trim)
        (def trim (* trim (clamp (- 1.0 (/ dt scale-decay)) 0.0 1.0)))))

(defun control-step (dt) {
    (var x (cable-out))
    (var v (speed-out))
    (var fade (clamp (/ x soft-zone) 0.0 1.0))
    (var f (clamp (* fade f-set) f-idle f-max))
    (if (= cal-on 1)
        (def trim 0.0)
        (trim-step f v (or (< (reel-limit v) 1.0) (> x x-max)) dt))
    ; past the end of the stroke, pull back harder the further out it goes
    (var f-end (if (> x x-max) (clamp (* 4000.0 (- x x-max)) 0.0 f-max) 0.0))
    (var f-pull (if (= cal-on 1) (* (reel-limit v) f) (motor-force (* f (+ 1.0 trim)) v)))
    (var fm (clamp (+ f-pull f-end) 0.0 f-max))
    (set-current (/ (* fm drum-r) kt))      ; set-current also feeds the firmware's command timeout
})

; 500 Hz force loop. If this thread dies or stalls, the firmware's own timeout releases the motor.
(defun control-loop ()
    (loopwhile t {
        (var dt (clamp (age t-step) 0.0 0.02))
        (def t-step (now))
        (if (and (= armed 1) (= (get-fault) 0))
            (control-step dt)
            {
                (set-current 0.0)
                (def trim 0.0)
                (if (not (= (get-fault) 0)) (def armed 0))
            })
        (sleep 0.002)
    }))

; ---- commands from the phone or the relay (COMM_CUSTOM_APP_DATA; floats are big-endian)
;   byte 0 = 1, bytes 1..4 = float32 force in newtons     set the weight
;   byte 0 = 2, byte 1 = 0 / 1                            disarm / arm (either ends calibration)
;   byte 0 = 3                                            call the present position "parked"
;   byte 0 = 4, bytes 1..4 = float32 force in newtons     a reading from the scale
;   byte 0 = 5, bytes 1..4 = float32 metres               travel over which the force fades in
;   byte 0 = 6, byte 1 = 0 / 1                            scale feedback off / on
;   byte 0 = 7, byte 1 = 0 / 1                            calibration off / on (send it after arming)
;   byte 0 = 8, bytes 1..4 and 5..8 = float32 kt, drag-n  use these until power-off; only while disarmed
; A packet that is too short for its command, or whose number is not one, is ignored.
(defun proc-data (data) {
    (var n (buflen data))
    (var cmd (if (> n 0) (bufget-u8 data 0) 0))
    (var v (if (>= n 5) (bufget-f32 data 1) 0.0))
    (var ok (and (>= n 5) (finite v)))
    (if (and (= cmd 1) ok) (def f-set (clamp v 0.0 f-max)))
    (if (and (= cmd 2) (>= n 2)) {
        (def cal-on 0)
        (def armed (if (= (bufget-u8 data 1) 1) 1 0))
    })
    (if (= cmd 3) (def home (get-dist)))
    (if (and (= cmd 4) ok) {
        (def f-meas v)
        (def t-meas (now))
        (def have-meas 1)
    })
    (if (and (= cmd 5) ok) (def soft-zone (clamp v 0.005 0.3)))
    (if (and (= cmd 6) (>= n 2)) (def trim-on (if (= (bufget-u8 data 1) 1) 1 0)))
    (if (and (= cmd 7) (>= n 2)) (def cal-on (if (= (bufget-u8 data 1) 1) 1 0)))
    (if (and (= cmd 8) (>= n 9) ok (= armed 0)) {
        (var d (bufget-f32 data 5))
        (if (and (>= v 0.2) (<= v 2.5) (>= d 0.0) (<= d 60.0)) {
            (def kt v)
            (def drag-n d)
        })
    })
})

(defun event-handler ()
    (loopwhile t
        (recv
            ((event-data-rx . (? data)) (proc-data data))
            (_ nil))))

; ---- telemetry, 20 Hz, big-endian float32 each: force setting, estimated handle force, cord out,
; speed, bus volts, two temperatures, then the scale's last reading and the correction, and for
; calibration: the motor's force by its current alone, kt, drag-n, and whether it is calibrating
(def tx (bufcreate 52))

(defun telemetry-fill () {
    (var f-motor (/ (* (get-iq) kt) drum-r))
    (bufset-f32 tx 0 f-set)
    (bufset-f32 tx 4 (+ f-motor
                        (* drag-n (clamp (/ (speed-out) v-eps) -1.0 1.0))))
    (bufset-f32 tx 8 (cable-out))
    (bufset-f32 tx 12 (speed-out))
    (bufset-f32 tx 16 (get-vin))
    (bufset-f32 tx 20 (get-temp-fet))
    (bufset-f32 tx 24 (get-temp-mot))
    (bufset-f32 tx 28 (if (scale-fresh) f-meas -1.0))
    (bufset-f32 tx 32 trim)
    (bufset-f32 tx 36 f-motor)
    (bufset-f32 tx 40 kt)
    (bufset-f32 tx 44 drag-n)
    (bufset-f32 tx 48 (if (= cal-on 1) 1.0 0.0))
})

(defun telemetry-loop ()
    (loopwhile t {
        (telemetry-fill)
        (send-data tx)
        (sleep 0.05)
    }))

; ---- start (the tests load everything above this line)
(def home (get-dist))
(def t-step (now))
(event-register-handler (spawn event-handler))
(event-enable 'event-data-rx)
(spawn 150 telemetry-loop)
(control-loop)
