extends SceneTree

func _initialize() -> void:
	var packed := load("res://scenes/main.tscn") as PackedScene
	assert(packed != null, "Main scene must load")
	var game = packed.instantiate()
	root.add_child(game)
	assert(not game.started, "Game should open on the title screen")
	game._start_game()
	assert(game.started, "Start action should enter the game")

	game.current_record.append(Vector2(190, 500))
	game.current_record_times.append(0.0)
	game.current_record.append(Vector2(290, 500))
	game.current_record_times.append(5.0)
	game.elapsed = 5.0
	game._end_loop()
	assert(game.echoes.size() == 1, "First loop should create one echo")
	game.echoes[0]["time"] = 2.5
	var halfway: Vector2 = game._echo_position(game.echoes[0])
	assert(halfway.distance_to(Vector2(240, 500)) < 1.0, "Echo should interpolate using recorded timestamps")

	game.current_record.append(Vector2(190, 500))
	game.current_record_times.append(0.0)
	game.current_record.append(Vector2(200, 500))
	game.current_record_times.append(1.0)
	game.elapsed = 1.0
	game._end_loop()
	assert(game.echoes.size() == 2, "Second loop should preserve the previous echo")
	assert(is_equal_approx(float(game.echoes[0]["time"]), 0.0), "Previous echoes must restart with each loop")

	assert(game._is_blocked(Vector2(634, 200)), "Arena partition must block movement")
	assert(not game._is_blocked(Vector2(600, 350)), "Open corridor must remain passable")
	# Echo history must remain bounded to avoid unbounded memory growth.
	for loop_index in range(5):
		game.current_record.clear()
		game.current_record_times.clear()
		game.current_record.append(Vector2(190 + loop_index, 500))
		game.current_record_times.append(0.0)
		game.current_record.append(Vector2(195 + loop_index, 500))
		game.current_record_times.append(0.5)
		game.elapsed = 0.5
		game._end_loop()
	assert(game.echoes.size() == 3, "Only the three most recent echoes should be retained")

	game._toggle_pause()
	assert(game.paused, "Pause action should pause the game")
	game._toggle_pause()
	assert(not game.paused, "Pause action should resume the game")

	print("PARADOKS gameplay checks passed")
	quit(0)
