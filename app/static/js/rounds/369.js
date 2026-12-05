class ThreeSixNine {
	static renderState(state) {
		// Get all question circles
		let circles = Array.from(document.querySelectorAll(".ThreeSixNine.circle"));

		// Highlight the current turn
		circles.forEach(circle => {
			let number = parseInt(circle.getAttribute("dsmtw-question-number"));
			circle.classList.remove("turn", "done");

			if (state.current_subround + 1 == number) {
				circle.classList.add("turn");
			} else if (number < state.current_subround + 1) {
				circle.classList.add("done");
			}
		});

		if (host) {
			document.getElementById("round_3-6-9_question").innerHTML = state.current_question.question;
			document.getElementById("round_3-6-9_answer").innerHTML = state.current_question.answer;
		}
	}
}