; Constant-force cable mode for the cmdrive board (VESC firmware, LispBM).
;
; STATUS: a starting point written from the VESC LispBM documentation. It has not been run
; on hardware. Try it first with the motor clamped down and a force of a few newtons.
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
(def kt 0.795)          ; N m per amp. Measure yours: 1.5 * 23 * flux linkage (Wb) from motor detection
(def f-max 1112.0)      ; N, 250 lbf
(def f-idle 20.0)       ; N kept on the cord while armed, so it never goes slack on the drum
(def v-in-max 1.2)      ; m/s, fastest the cord is reeled in: a released handle must not whip
(def v-band 0.5)        ; m/s over which the reel-in force fades to zero above v-in-max
(def drag-n 14.0)       ; N of motor drag felt at the cord; measure by pulling slowly with a scale
(def v-eps 0.03)        ; m/s, speed over which the drag correction changes sign
(def soft-zone 0.05)    ; m of travel over which the force fades in from the parked position
(def x-max 2.0)         ; m, do not let more cord out than this (keeps the dead wraps on the drum)

(def f-set 0.0)         ; N, the "weight" (written by the app)
(def armed 0)           ; 1 = apply force
(def home 0.0)          ; (get-dist) at the parked position

(defun clamp (x lo hi) (if (< x lo) lo (if (> x hi) hi x)))

; Cable paid out from the parked position, and its speed (positive = being pulled out)
(defun cable-out () (- home (get-dist)))
(defun speed-out () (- 0.0 (get-speed)))

; Motor force that makes the user feel f at the handle
(defun motor-force (f v-out) {
    (var drag (* drag-n (clamp (/ v-out v-eps) -1.0 1.0)))      ; drag helps the motor on the way out
    (var v-in (- 0.0 v-out))
    (var limit (clamp (- 1.0 (/ (- v-in v-in-max) v-band)) 0.0 1.0))
    (* limit (- f drag))
})

(defun control-step () {
    (var x (cable-out))
    (var v (speed-out))
    (var fade (clamp (/ x soft-zone) 0.0 1.0))
    (var f (clamp (* fade f-set) f-idle f-max))
    ; past the end of the stroke, pull back harder the further out it goes
    (var f-end (if (> x x-max) (clamp (* 4000.0 (- x x-max)) 0.0 f-max) 0.0))
    (var fm (clamp (+ (motor-force f v) f-end) 0.0 f-max))
    (set-current (/ (* fm drum-r) kt))      ; set-current also feeds the firmware's command timeout
})

; 500 Hz force loop. If this thread dies or stalls, the firmware's own timeout releases the motor.
(defun control-loop ()
    (loopwhile t {
        (if (and (= armed 1) (= (get-fault) 0))
            (control-step)
            {
                (set-current 0.0)
                (if (not (= (get-fault) 0)) (def armed 0))
            })
        (sleep 0.002)
    }))

; ---- commands from the phone (VESC Tool Qml page or any BLE client: COMM_CUSTOM_APP_DATA)
;   byte 0 = 1, bytes 1..4 = float32 force in newtons     set the weight
;   byte 0 = 2, byte 1 = 0 / 1                            disarm / arm
;   byte 0 = 3                                            call the present position "parked"
(defun proc-data (data) {
    (var cmd (bufget-u8 data 0))
    (if (= cmd 1) (def f-set (clamp (bufget-f32 data 1) 0.0 f-max)))
    (if (= cmd 2) (def armed (if (= (bufget-u8 data 1) 1) 1 0)))
    (if (= cmd 3) (def home (get-dist)))
})

(defun event-handler ()
    (loopwhile t
        (recv
            ((event-data-rx . (? data)) (proc-data data))
            (_ nil))))

; ---- telemetry, 20 Hz: force setting, estimated handle force, cord out, speed, bus volts, temperatures
(def tx (bufcreate 28))

(defun telemetry-loop ()
    (loopwhile t {
        (bufset-f32 tx 0 f-set)
        (bufset-f32 tx 4 (+ (/ (* (get-iq) kt) drum-r)
                            (* drag-n (clamp (/ (speed-out) v-eps) -1.0 1.0))))
        (bufset-f32 tx 8 (cable-out))
        (bufset-f32 tx 12 (speed-out))
        (bufset-f32 tx 16 (get-vin))
        (bufset-f32 tx 20 (get-temp-fet))
        (bufset-f32 tx 24 (get-temp-mot))
        (send-data tx)
        (sleep 0.05)
    }))

(def home (get-dist))
(event-register-handler (spawn event-handler))
(event-enable 'event-data-rx)
(spawn 150 telemetry-loop)
(control-loop)
