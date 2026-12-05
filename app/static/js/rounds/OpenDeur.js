class OpenDeur {
	static renderState(state) {
		let questioneersElement = document.getElementById("round_Open deur_questioneers");
		questioneersElement.classList.remove("d-none");
		let answersElement = document.getElementById("round_Open deur_answers");
		answersElement.classList.remove("d-none");

		// No answer time, so show questioneers
		if (!state.answer_time) {
			answersElement.classList.add("d-none");

			questioneersElement.innerHTML = "";
			questioneersElement.style.setProperty("--cols", state.no_players <= 4 ? state.no_players : Math.ceil(state.no_players / 2));
	
			for (let i = 0; i < state.no_players; i++) {
				let card = document.createElement("button");
				card.type = "button";
				card.className = "questioneer-card";

				let image = document.createElement("img");
				image.className = "questioneer";
				image.alt = `Vraagsteller ${i + 1}`;
				image.src = state.available_questions[i].image;

				let label = document.createElement("span");
				label.textContent = `Vraag ${i + 1}`;

				if (state.question_history.includes(i)) {
					card.classList.add("chosen");
					card.disabled = true;
				} else {
					card.onclick = () => {
						dsmtw.openDeurChoose(i);
					};
				}

				card.appendChild(image);
				card.appendChild(label);
				questioneersElement.appendChild(card);
			}
		}
		// Answer time, so show answers
		else {
			questioneersElement.classList.add("d-none");

			if (host) {
				document.getElementById("round_Open deur_question").innerHTML = 
					state.current_question.question;
			}
		}
	}
}