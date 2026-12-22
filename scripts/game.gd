extends Node2D

const LOOP_SECONDS := 60.0
const WORLD := Rect2(90, 105, 1100, 530)
const PLAYER_SPEED := 245.0
const START_POS := Vector2(190, 500)
const SWITCH_A := Vector2(470, 250)
const SWITCH_B := Vector2(805, 465)
const EXIT_POS := Vector2(1080, 180)
const PLAYER_RADIUS := 15.0
const END_LOOP_BUTTON := Rect2(1000, 205, 180, 48)
const START_BUTTON := Rect2(470, 485, 340, 72)

var player := START_POS
var elapsed := 0.0
var current_record: Array[Vector2] = []
var current_record_times: Array[float] = []
var echoes: Array = []
var won := false
var paused := false
var started := false
var touch_origin := Vector2.ZERO
var touch_vector := Vector2.ZERO
var touching := false
var best_time := 0.0
var pulse := 0.0

func _ready() -> void:
	queue_redraw()

func _process(delta: float) -> void:
	if not started:
		pulse += delta
		queue_redraw()
		return
	if paused:
		queue_redraw()
		return
	if won:
		pulse += delta
		queue_redraw()
		return
	pulse += delta
	elapsed += delta
	var direction := Input.get_vector("move_left", "move_right", "move_up", "move_down")
	if touching:
		direction = touch_vector
	if direction.length() > 0.08:
		var motion := direction.normalized() * PLAYER_SPEED * delta
		var candidate_x := _clamp_to_world(player + Vector2(motion.x, 0.0))
		if not _is_blocked(candidate_x):
			player.x = candidate_x.x
		var candidate_y := _clamp_to_world(player + Vector2(0.0, motion.y))
		if not _is_blocked(candidate_y):
			player.y = candidate_y.y
	current_record.append(player)
	current_record_times.append(elapsed)
	for echo in echoes:
		echo["time"] = minf(float(echo["time"]) + delta, LOOP_SECONDS)
	if _all_switches_active() and player.distance_to(EXIT_POS) < 42:
		won = true
		best_time = elapsed
	if elapsed >= LOOP_SECONDS:
		_end_loop()
	queue_redraw()

func _clamp_to_world(p: Vector2) -> Vector2:
	return Vector2(clampf(p.x, WORLD.position.x + PLAYER_RADIUS, WORLD.end.x - PLAYER_RADIUS), clampf(p.y, WORLD.position.y + PLAYER_RADIUS, WORLD.end.y - PLAYER_RADIUS))

func _is_blocked(p: Vector2) -> bool:
	var barriers: Array[Rect2] = [
		Rect2(625, 105, 18, 205),
		Rect2(330, 395, 18, 240)
	]
	for barrier in barriers:
		var nearest := Vector2(clampf(p.x, barrier.position.x, barrier.end.x), clampf(p.y, barrier.position.y, barrier.end.y))
		if p.distance_to(nearest) < PLAYER_RADIUS + 1.0:
			return true
	return false

func _end_loop() -> void:
	if current_record.size() > 1:
		echoes.append({
			"path": current_record.duplicate(),
			"times": current_record_times.duplicate(),
			"duration": maxf(elapsed, 0.05),
			"time": 0.0
		})
		if echoes.size() > 3:
			echoes.pop_front()
	for echo in echoes:
		echo["time"] = 0.0
	current_record.clear()
	current_record_times.clear()
	player = START_POS
	elapsed = 0.0

func _echo_position(echo: Dictionary) -> Vector2:
	var path: Array = echo["path"]
	var times: Array = echo["times"]
	if path.is_empty():
		return START_POS
	var playback_time := minf(float(echo["time"]), float(echo["duration"]))
	if playback_time <= float(times[0]):
		return path[0]
	for i in range(times.size() - 1):
		var t0 := float(times[i])
		var t1 := float(times[i + 1])
		if playback_time <= t1:
			var blend := inverse_lerp(t0, t1, playback_time)
			return (path[i] as Vector2).lerp(path[i + 1] as Vector2, blend)
	return path[path.size() - 1]

func _all_switches_active() -> bool:
	var a := player.distance_to(SWITCH_A) < 38
	var b := player.distance_to(SWITCH_B) < 38
	for echo in echoes:
		var p := _echo_position(echo)
		a = a or p.distance_to(SWITCH_A) < 38
		b = b or p.distance_to(SWITCH_B) < 38
	return a and b

func _switch_active(pos: Vector2) -> bool:
	if player.distance_to(pos) < 38:
		return true
	for echo in echoes:
		if _echo_position(echo).distance_to(pos) < 38:
			return true
	return false

func _toggle_pause() -> void:
	if won:
		return
	paused = not paused
	if paused:
		touching = false
		touch_vector = Vector2.ZERO

func _start_game() -> void:
	started = true
	elapsed = 0.0
	player = START_POS
	current_record.clear()
	current_record_times.clear()
	echoes.clear()
	paused = false
	won = false

func _input(event: InputEvent) -> void:
	if not started:
		if event is InputEventScreenTouch and event.pressed and START_BUTTON.has_point(event.position):
			_start_game()
			get_viewport().set_input_as_handled()
		elif event is InputEventMouseButton and event.pressed and START_BUTTON.has_point(event.position):
			_start_game()
			get_viewport().set_input_as_handled()
		elif event is InputEventKey and event.pressed and event.keycode in [KEY_ENTER, KEY_SPACE]:
			_start_game()
			get_viewport().set_input_as_handled()
		return
	if event is InputEventKey and event.pressed and event.keycode in [KEY_ESCAPE, KEY_P]:
		_toggle_pause()
		get_viewport().set_input_as_handled()
		return
	if paused:
		if event is InputEventScreenTouch and event.pressed:
			_toggle_pause()
		elif event is InputEventMouseButton and event.pressed:
			_toggle_pause()
		elif event is InputEventKey and event.pressed:
			_toggle_pause()
		get_viewport().set_input_as_handled()
		return
	if event is InputEventScreenTouch:
		if event.pressed and event.position.x > 1160 and event.position.y < 110:
			_toggle_pause()
		elif event.pressed and END_LOOP_BUTTON.has_point(event.position):
			_end_loop()
			get_viewport().set_input_as_handled()
		elif event.pressed and event.position.x < 360 and event.position.y > 390 and not touching:
			touching = true
			touch_origin = Vector2(150, 560)
			touch_vector = (event.position - touch_origin).limit_length(75.0) / 75.0
		elif not event.pressed and touching:
			touching = false
			touch_vector = Vector2.ZERO
	elif event is InputEventMouseButton and event.pressed and event.position.x > 1160 and event.position.y < 110:
		_toggle_pause()
	elif event is InputEventMouseButton and event.pressed and END_LOOP_BUTTON.has_point(event.position):
		_end_loop()
		get_viewport().set_input_as_handled()
	elif event is InputEventScreenDrag and touching:
		touch_vector = (event.position - touch_origin).limit_length(75.0) / 75.0
	elif event is InputEventKey and event.pressed and event.keycode == KEY_SPACE:
		_end_loop()

func _draw() -> void:
	_draw_backdrop()
	if not started:
		_draw_title_screen()
		return
	_draw_arena()
	_draw_switch(SWITCH_A, "01", _switch_active(SWITCH_A))
	_draw_switch(SWITCH_B, "02", _switch_active(SWITCH_B))
	_draw_exit()
	for i in range(echoes.size()):
		var p := _echo_position(echoes[i])
		_draw_echo(p, i)
	_draw_player()
	_draw_hud()
	_draw_touch_control()

	if won:
		_draw_victory()
	elif paused:
		_draw_pause_overlay()

func _draw_title_screen() -> void:
	draw_circle(Vector2(640, 285), 210 + sin(pulse * 1.2) * 7.0, Color(0.12, 0.55, 0.78, 0.035))
	draw_arc(Vector2(640, 285), 178, pulse * 0.08, pulse * 0.08 + TAU * 0.82, 96, Color(0.24, 0.78, 0.96, 0.30), 2.0)
	draw_arc(Vector2(640, 285), 194, -pulse * 0.05, -pulse * 0.05 + TAU * 0.66, 96, Color(0.62, 0.43, 0.98, 0.22), 1.5)
	draw_string(ThemeDB.fallback_font, Vector2(640, 215), "P A R A D O K S", HORIZONTAL_ALIGNMENT_CENTER, 700, 48, Color("#e2f8ff"))
	draw_string(ThemeDB.fallback_font, Vector2(640, 260), "GEÇMİŞİN, GELECEĞİNİ DEĞİŞTİREBİLİR", HORIZONTAL_ALIGNMENT_CENTER, 700, 14, Color("#79b8d2"))
	draw_rect(Rect2(360, 305, 560, 112), Color("#0c1b30", 0.88), true)
	draw_rect(Rect2(360, 305, 560, 112), Color("#315c79", 0.75), false, 1.5, true)
	draw_string(ThemeDB.fallback_font, Vector2(640, 345), "60 SANİYELİK ZAMAN DÖNGÜLERİ", HORIZONTAL_ALIGNMENT_CENTER, 520, 17, Color("#d6f2ff"))
	draw_string(ThemeDB.fallback_font, Vector2(640, 378), "Hareketlerini kaydet. Yankılarınla iki enerji anahtarını etkinleştir.", HORIZONTAL_ALIGNMENT_CENTER, 530, 13, Color("#91b4c9"))
	draw_rect(START_BUTTON, Color("#123e55"), true)
	draw_rect(START_BUTTON, Color("#58d8ef"), false, 2.0, true)
	draw_string(ThemeDB.fallback_font, Vector2(640, 529), "OYUNA BAŞLA", HORIZONTAL_ALIGNMENT_CENTER, 300, 22, Color("#e5fbff"))
	draw_string(ThemeDB.fallback_font, Vector2(640, 595), "DOKUN  •  ENTER", HORIZONTAL_ALIGNMENT_CENTER, 260, 12, Color("#719eb7"))
	draw_string(ThemeDB.fallback_font, Vector2(640, 670), "BİR PARADOKS STÜDYOSU DENEYİMİ", HORIZONTAL_ALIGNMENT_CENTER, 500, 11, Color("#45647b"))

func _draw_touch_control() -> void:
	var base := Vector2(150, 560)
	draw_circle(base, 54, Color(0.18, 0.55, 0.78, 0.10))
	draw_arc(base, 48, 0, TAU, 56, Color(0.35, 0.75, 0.95, 0.30), 2.0)
	draw_circle(base + touch_vector * 34 if touching else base, 19, Color(0.45, 0.82, 1.0, 0.48))
	draw_string(ThemeDB.fallback_font, Vector2(105, 635), "HAREKET", HORIZONTAL_ALIGNMENT_LEFT, 100, 11, Color("#6d9db8"))

func _draw_backdrop() -> void:
	draw_rect(Rect2(Vector2.ZERO, Vector2(1280, 720)), Color("#080d1d"))
	for i in range(16):
		var y := float(i) * 52.0 + fposmod(pulse * 8.0, 52.0)
		draw_line(Vector2(0, y), Vector2(1280, y), Color(0.12, 0.28, 0.42, 0.12), 1.0)
	for i in range(25):
		var x := float(i) * 54.0
		draw_line(Vector2(x, 0), Vector2(x, 720), Color(0.12, 0.28, 0.42, 0.10), 1.0)
	for i in range(34):
		var x := fposmod(float(i) * 173.0 + pulse * (8.0 + float(i % 3) * 3.0), 1280.0)
		var y := fposmod(float(i) * 97.0, 720.0)
		draw_circle(Vector2(x, y), 1.3, Color(0.3, 0.75, 1.0, 0.35))

func _draw_arena() -> void:
	draw_rect(WORLD, Color("#101d32"), true)
	draw_rect(WORLD, Color("#28516b"), false, 2, true)
	for x in range(120, 1180, 55):
		for y in range(135, 620, 55):
			draw_circle(Vector2(x, y), 1.4, Color(0.25, 0.55, 0.7, 0.25))
	# Architectural partitions and luminous trims
	draw_rect(Rect2(625, 105, 18, 205), Color("#1c3850"))
	draw_rect(Rect2(625, 105, 3, 205), Color("#4ac8ed", 0.8))
	draw_rect(Rect2(330, 395, 18, 240), Color("#1c3850"))
	draw_rect(Rect2(330, 395, 3, 240), Color("#4ac8ed", 0.8))
	draw_line(Vector2(90, 360), Vector2(330, 360), Color("#24445d"), 3)
	draw_line(Vector2(900, 330), Vector2(1190, 330), Color("#24445d"), 3)

func _draw_switch(pos: Vector2, label: String, active: bool) -> void:
	var color := Color("#57f0ce") if active else Color("#e9a94f")
	var glow := 0.55 + sin(pulse * 3.0) * 0.12
	draw_circle(pos, 34, Color(color, 0.07))
	draw_arc(pos, 27, 0, TAU, 64, Color(color, 0.45), 2.0)
	draw_circle(pos, 17, Color(color, 0.18))
	draw_circle(pos, 8, Color(color, glow))
	draw_string(ThemeDB.fallback_font, pos + Vector2(-9, -42), label, HORIZONTAL_ALIGNMENT_CENTER, 40, 12, Color("#d5eafa"))

func _draw_exit() -> void:
	var active := _all_switches_active()
	var c := Color("#67f7d1") if active else Color("#567087")
	draw_circle(EXIT_POS, 46, Color(c, 0.08))
	draw_arc(EXIT_POS, 34 + sin(pulse * 2.0) * 3.0, 0, TAU, 64, c, 3.0)
	draw_rect(Rect2(EXIT_POS - Vector2(12, 22), Vector2(24, 44)), Color(c, 0.22))
	draw_string(ThemeDB.fallback_font, EXIT_POS + Vector2(-22, 59), "ÇIKIŞ", HORIZONTAL_ALIGNMENT_CENTER, 60, 13, c)

func _draw_player() -> void:
	draw_circle(player, 27, Color("#38c9ff", 0.12))
	draw_circle(player, 18, Color("#132f4c"))
	draw_arc(player, 18, 0, TAU, 48, Color("#64ddff"), 2.5)
	draw_circle(player, 6, Color("#d9f8ff"))
	draw_line(player + Vector2(0, -10), player + Vector2(0, -19), Color("#d9f8ff"), 2)

func _draw_echo(pos: Vector2, index: int) -> void:
	var c := Color("#b08cff", 0.8 - float(index) * 0.12)
	draw_circle(pos, 23, Color(c, 0.10))
	draw_arc(pos, 16, 0, TAU, 40, c, 2.0)
	draw_circle(pos, 5, Color(c, 0.9))
	draw_line(pos + Vector2(-10, 0), pos + Vector2(10, 0), Color(c, 0.7), 1.5)

func _draw_hud() -> void:
	draw_string(ThemeDB.fallback_font, Vector2(92, 55), "P A R A D O K S", HORIZONTAL_ALIGNMENT_LEFT, 400, 25, Color("#d8f4ff"))
	draw_string(ThemeDB.fallback_font, Vector2(94, 80), "ZAMAN DÖNGÜSÜ // SEKTÖR 01", HORIZONTAL_ALIGNMENT_LEFT, 400, 12, Color("#6d9db8"))
	var remaining := maxf(0.0, LOOP_SECONDS - elapsed)
	draw_string(ThemeDB.fallback_font, Vector2(1080, 57), "%02d:%02d" % [int(remaining) / 60, int(remaining) % 60], HORIZONTAL_ALIGNMENT_RIGHT, 120, 25, Color("#f0f7ff"))
	draw_rect(Rect2(1192, 35, 48, 48), Color("#18344b"), true)
	draw_rect(Rect2(1192, 35, 48, 48), Color("#4b91ad"), false, 1, true)
	draw_string(ThemeDB.fallback_font, Vector2(1206, 67), "Ⅱ", HORIZONTAL_ALIGNMENT_CENTER, 24, 23, Color("#d8f4ff"))
	draw_rect(Rect2(960, 70, 220, 4), Color("#233e55"))
	draw_rect(Rect2(960, 70, 220.0 * remaining / LOOP_SECONDS, 4), Color("#50d8ed"))
	draw_string(ThemeDB.fallback_font, Vector2(94, 674), "HAREKET ET  •  GEÇMİŞİNİ KULLAN  •  İKİ ANAHTARI EŞLEŞTİR", HORIZONTAL_ALIGNMENT_LEFT, 850, 14, Color("#84a8bf"))
	draw_string(ThemeDB.fallback_font, Vector2(1180, 674), "DÖNGÜ %d/4" % mini(echoes.size() + 1, 4), HORIZONTAL_ALIGNMENT_RIGHT, 180, 14, Color("#b69aff"))
	# Objective panel
	draw_rect(Rect2(930, 115, 250, 72), Color("#0b1728", 0.9), true)
	draw_rect(Rect2(930, 115, 250, 72), Color("#28445c"), false, 1, true)
	draw_string(ThemeDB.fallback_font, Vector2(950, 141), "GÖREV", HORIZONTAL_ALIGNMENT_LEFT, 180, 12, Color("#6e9cb8"))
	draw_string(ThemeDB.fallback_font, Vector2(950, 166), "Yankılarınla iki anahtarı eşleştir", HORIZONTAL_ALIGNMENT_LEFT, 220, 13, Color("#d6e9f5"))
	draw_rect(END_LOOP_BUTTON, Color("#12344a"), true)
	draw_rect(END_LOOP_BUTTON, Color("#3b9dbd"), false, 1.5, true)
	draw_string(ThemeDB.fallback_font, END_LOOP_BUTTON.position + Vector2(22, 30), "DÖNGÜYÜ BİTİR", HORIZONTAL_ALIGNMENT_LEFT, 150, 14, Color("#bdefff"))

func _draw_victory() -> void:
	draw_rect(Rect2(0, 0, 1280, 720), Color(0.01, 0.03, 0.08, 0.82))
	draw_rect(Rect2(310, 220, 660, 280), Color("#101f35"), true)
	draw_rect(Rect2(310, 220, 660, 280), Color("#5ce8d0"), false, 2, true)
	draw_string(ThemeDB.fallback_font, Vector2(640, 305), "ZAMAN KIRILDI", HORIZONTAL_ALIGNMENT_CENTER, 500, 34, Color("#d9fff7"))
	draw_string(ThemeDB.fallback_font, Vector2(640, 360), "Geçmişinle birlikte imkânsızı başardın.", HORIZONTAL_ALIGNMENT_CENTER, 560, 17, Color("#9bbbd0"))
	draw_string(ThemeDB.fallback_font, Vector2(640, 425), "YENİDEN OYNAMAK İÇİN DOKUN", HORIZONTAL_ALIGNMENT_CENTER, 500, 15, Color("#62e9d2"))

func _unhandled_input(event: InputEvent) -> void:
	if won and (event is InputEventScreenTouch or event is InputEventMouseButton or (event is InputEventKey and event.pressed)):
		get_tree().reload_current_scene()

func _draw_pause_overlay() -> void:
	draw_rect(Rect2(0, 0, 1280, 720), Color(0.01, 0.03, 0.08, 0.78))
	draw_rect(Rect2(390, 235, 500, 250), Color("#101f35"), true)
	draw_rect(Rect2(390, 235, 500, 250), Color("#4b91ad"), false, 2, true)
	draw_string(ThemeDB.fallback_font, Vector2(640, 320), "DURAKLATILDI", HORIZONTAL_ALIGNMENT_CENTER, 420, 32, Color("#d9f4ff"))
	draw_string(ThemeDB.fallback_font, Vector2(640, 385), "DEVAM ETMEK İÇİN DOKUN VEYA TUŞA BAS", HORIZONTAL_ALIGNMENT_CENTER, 450, 14, Color("#80b5cc"))
