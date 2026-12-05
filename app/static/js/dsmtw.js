class DeSlimsteMens extends Gameshow {
	constructor() {
		super();

		this.websocket.on('points_awarded', (pointsAwarded) => { 
			this.pointsAwarded(pointsAwarded); });
		this.websocket.on('clock_start', () => { 
			this.clockStarted(); });
		this.websocket.on('clock_stop', () => { 
			this.clockStopped(); });
		this.websocket.on('video', (filename) => { 
			AuxiliaryMedia.playVideo(filename); });
		this.websocket.on('play_main_intro_client', () => { 
			this.playMainIntroClient(); });
		this.websocket.on('play_round_intro_client', (roundText) => { 
			this.playRoundIntroClient(roundText); });
		this.websocket.on('close_video_all', () => { 
			AuxiliaryMedia.closeVideo(); });
		this.websocket.on('restart_failed', (message) => {
			alert("Herstarten is niet gelukt, het huidige spel loopt verder.\n\n" + message); });

		this._currentSubroundText = null;

		this.scoreDomBuilt = false;

		this.scores = new Scores();

		this.latestState = null;
	}

	renderState(state) {
		// A new game (Herstart spel, or a new game from the start page): wipe what's
		// left of the old one before rendering, as if this screen just opened
		if (this.latestState != null && state.game_id !== this.latestState.game_id) {
			this.resetForNewGame();
		}

		// First state render
		if (this.latestState == null) {
			this.latestState = state;

			// We need to make a timer so we can cancel it, basically
			this.setupTimer();
		}

		// Detect game start - automatic intro disabled, use manual intro buttons instead
		// if (!this.latestState.running && state.running && !host) {
		// 	Bumper.playBumper("De Slimste Mens Ter Wereld", true);
		// 	Sound.playSound("intro");
		// }

		// Detect game win
		if (this.latestState.running && !state.running && !host) {
			Sound.playSound("finale");
		}

		// Detect round change
		if ((this.latestState.current_round_text != state.current_round_text) && !host) {
			Bumper.playBumper(state.current_round_text);
			Sound.playSound("bumper");
		}
		
		// Update data-round attribute for CSS styling (also on the first render)
		const gameContainer = document.querySelector('.game');
		if (gameContainer) {
			gameContainer.setAttribute('data-round', state.running ? state.current_round_text : 'start');
		}

		// If the clock has been stopped server side (this is possible when all answers were found),
		// we need to stop our local clock
		if (!state.timer_running && this.timer.running) {
			this.clockStopped();
		}

		// A screen that (re)connects while the clock runs picks it up where the server is
		if (state.timer_running && !this.timer.running) {
			this.latestState = state;
			this.clockStarted();
		}

		// Save the latest state
		this.latestState = state;

		// Pass to super method
		super.renderState(state);

		// Debug
		const roundLabel = document.getElementById("currentround");
		if (roundLabel) {
			roundLabel.textContent = state.running ? state.current_round_text : "Nog niet gestart";
		}

		// Hide all rounds...
		let roundContainers = document.getElementsByClassName("round");
		let currentRound = state.current_round_text;
		// Only render the game if it is running
		Array.from(roundContainers).forEach(roundContainer => roundContainer.classList.remove("current"));
		if (!state.running) {
			currentRound = "start";
		}

		// ..then only show the current one
		// or render game start if host
		document.getElementById(`round_${currentRound}`).classList.add("current");

		// Add a specific class if to_advance is not null
		const waiting = state.to_advance != null;
		if (waiting != document.body.classList.contains("unadvanced")) {
			// "Verder" just appeared or disappeared: ignore taps for a moment,
			// so a double tap on Goed / Fout / Verder doesn't also press the next button
			this.lockInput();
		}
		document.body.classList.toggle("unadvanced", waiting);

		document.body.classList.remove("clocktogglevisible");
		// Add a specific class if clock toggle is visible
		if (state.clock_visible) {
			document.body.classList.add("clocktogglevisible");
		}

		// Round-specific rendering
		switch (state.current_round_text) {
			case "3-6-9":
				ThreeSixNine.renderState(state);
				break;
			case "Open deur":
				OpenDeur.renderState(state);
				Answers.renderAnswers(state);
				break;
			case "Puzzel":
				Puzzel.renderState(state);
				Answers.renderAnswers(state);
				break;
			case "Galerij":
				Galerij.renderState(state);
				Answers.renderAnswers(state);
				break;
			case "Collectief geheugen":
				CollectiefGeheugen.renderState(state);
				Answers.renderAnswers(state);
				break;
			case "Finale":
				Finale.renderState(state);
				Answers.renderAnswers(state);
				break;
		}

		// Render scores
		// The second argument will block score updating if the timer is running
		this.scores.renderState(state, !this.timer.running);

		// Toggle the clock button UI
		// "Start klok" and "Stop klok"
		this.setClockUI(state.timer_running);

		// Render auxiliary media (if necessary)
		AuxiliaryMedia.renderState(state);

		// Host/client-specific rendering
		if (host)
		{
			this.renderStateHost(state);
		}
		else
		{
			this.renderStateGame(state);
		}
	}

	resetForNewGame() {
		if (this.timer) {
			this.timer.stop(false);
		}
		AuxiliaryMedia.closeVideo();
		document.querySelectorAll("audio[id^='snd_']").forEach(sound => sound.pause());
		document.getElementById("bumper").className = "d-none";
		// Rebuild the scoreboard: finalists only, or other players, came from the old game
		document.getElementById("scores").innerHTML = "";
		this.scores = new Scores();
		// No "game over" sound or round bumper for the jump back to the start
		this.latestState = null;
	}

	renderStateHost(state) {

	}

	renderStateGame(state) {

	}

	/* Double-tap guard */
	lockInput(ms = DeSlimsteMens.INPUT_LOCK_MS) {
		this.inputLockedUntil = Date.now() + ms;
		document.body.classList.add("input-locked");
		clearTimeout(this.inputLockTimer);
		this.inputLockTimer = setTimeout(() => document.body.classList.remove("input-locked"), ms);
	}

	inputLocked() {
		return Date.now() < (this.inputLockedUntil || 0);
	}

	/* Communication */
	correct(answerValue = null)
	{
		if (this.inputLocked()) return;
		this.websocket.emit("answer_correct", answerValue);
	}

	pass()
	{
		if (this.inputLocked()) return;
		this.websocket.emit("answer_pass");
	}

	openDeurChoose(questioneerIndex) {
		this.websocket.emit("open_deur_choose", questioneerIndex);
	}

	pointsAwarded(pointsAwarded) {
		if (this.latestState.current_round_text != "Finale" && pointsAwarded != null) {
			this.timer.currentPoints += pointsAwarded;
			this.timer.tick(false);
		}

		if (!host && pointsAwarded != null) {
			Sound.playSound("correct");
		}
	}

	setupTimer() {
		// clock_seconds_left counts a clock that is already running on the server
		const secondsLeft = this.latestState.clock_seconds_left ?? this.latestState.active_player.points;
		this.timer = new Timer(this.scores,
							   this.latestState.active_player_index,
							   Math.round(secondsLeft));
	}

	clockStart() {
		this.websocket.emit("clock_start");
	}

	clockStarted() {
		// Never leave an old timer ticking next to the new one
		if (this.timer && this.timer.running) {
			this.timer.stop();
		}
		this.setupTimer();
		this.timer.start();
	}

	clockStop() {
		this.websocket.emit("clock_stop");
	}

	clockStopped() {
		this.timer.stop();
	}

	clockToggle() {
		this.websocket.emit("clock_toggle");
	}

	setClockUI(timer_running) {
		document.getElementById("button_clock_toggle").innerHTML = 
			timer_running ? "Stop klok" : "Start klok";
	}

	releaseAdvance() {
		if (this.inputLocked()) return;
		this.lockInput();
		this.websocket.emit("release_advance");
	}

	playMainIntroClient() {
		if (!host) {
			Bumper.playBumper("De Slimste Mens Ter Wereld", true);
			Sound.playSound("intro");
		}
	}

	playRoundIntroClient(roundText) {
		if (!host) {
			Bumper.playBumper(roundText);
			Sound.playSound("bumper");
		}
	}
}

// How long taps are ignored right after "Verder" appears or is pressed
DeSlimsteMens.INPUT_LOCK_MS = 700;

dsmtw = new DeSlimsteMens();
