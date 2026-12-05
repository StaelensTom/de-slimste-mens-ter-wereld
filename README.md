# De Slimste Mens Ter Wereld 🎮

An interactive web-based game show application based on the popular Belgian quiz show "De Slimste Mens Ter Wereld" (The Smartest Person in the World).

This repository was forked from [AntheSevenants](https://github.com/AntheSevenants/dsmtw)

## ✨ Features

- **Dual-screen setup**: Separate views for host (presenter) and players (audience display)
- **Online question management**: Create and edit questions through a web interface
- **Multiple game rounds**: 3-6-9, Open deur, Puzzel, Galerij, Collectief geheugen, and Finale
- **YouTube integration**: Use YouTube videos instead of file uploads to save storage
- **Real-time gameplay**: Socket.io-based live updates across all connected devices
- **Customizable intros**: Manual control over game show intros and bumpers

## 🎯 Game Rounds

1. **3-6-9**: Answer questions for 3, 6, or 9 points based on difficulty
2. **Open deur**: Choose from multiple video questions
3. **Puzzel**: Solve word puzzles with hints
4. **Galerij**: Identify items from a series of images
5. **Collectief geheugen**: List items from a category after watching a video
6. **Finale**: Final showdown with accumulated points as time

## 🚀 Deployment on Render (Free Tier)

The game runs on [Render](https://render.com) and stores all questions in [Supabase](https://supabase.com). See [RENDER_DEPLOYMENT.md](RENDER_DEPLOYMENT.md) for the full setup.

### Where questions are stored

Supabase is the **only** place questions live:
- Questions: tables `question_sets` and `questions` (one row per question, JSON data per round format)
- Uploaded images: Storage bucket `question-media`, referenced by their public URL
- The template set `default` is copied when you create a new set; its sample media ship with the app in `app/static/media/`

Nothing is stored on Render's disk, so deploys and restarts never lose questions.

## 🎮 How to Play

### Setup

1. **Navigate to the landing page** at your deployed URL
2. **Select a question set**
3. **Enter player names** (2-4 players recommended)
4. **Click "Start Game"**

### Dual-Screen Setup

Open **two browser windows**:

1. **Player View** (for audience/screen):
   - Full URL: `https://your-app.onrender.com/game`
   - Shows questions, answers, scores, and media
   - Display this on a TV or projector

2. **Host View** (for presenter):
   - Add `?host=true` to URL: `https://your-app.onrender.com/game?host=true`
   - Shows control buttons and debug information
   - Keep this on the presenter's device

Both views stay synchronized in real-time!

## 📝 Managing Questions

### Online Editor

1. Navigate to **"Beheer vragenlijsten"** (Manage Questions) and enter the editor password
2. Select a question set and a round
3. Create or modify questions
4. Click **"💾 Opslaan"**: the round is saved to the database in one step. If someone else saved the same round in the meantime, the editor asks before overwriting.

The `default` set is the template for new sets and can't be deleted. Each question is checked before saving (fields per round, links must start with `https://`). Use the backup buttons to download or restore sets as JSON.

### Question Format

Each round has its own format (stored as JSON per question):

- **3-6-9**: `question`, `answer` (15 questions)
- **Open deur**: `question`, `answers[4]`, `image`, `video` (YouTube URL)
- **Puzzel**: `keywords[]`, `answer`
- **Galerij**: `images[10]`, `answers[10]`
- **Collectief geheugen**: `answers[5]`, `image`, `video` (YouTube URL)
- **Finale**: `question`, `answers[5]`

### Writing new question sets

[`quizmaster/`](quizmaster/) has a playbook per round and a checker that validates a new set against the game's own rules, finds repeats of earlier questions and checks that videos and images work: `python -m quizmaster.check draft.json --against-db --check-links --out new-set.json`. Import the result with the editor's backup restore.

### Best Practices

- Use **YouTube URLs** for videos (auto-extracts thumbnails)
- Use **image hosting URLs** (Imgur, Cloudinary, etc.) for images
- Test questions in the editor before playing
- Create backup copies of your question sets

## 💻 Local Development

### Prerequisites

- Python 3.12 or higher
- pip (Python package manager)

### Installation

1. Clone the repository:
   ```bash
   git clone https://github.com/YOUR-USERNAME/de-slimste-mens-ter-wereld.git
   cd de-slimste-mens-ter-wereld
   ```

2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

3. Create a `.env` file (never commit it) with your Supabase settings:
   ```
   SUPABASE_URL=https://<project-ref>.supabase.co
   SUPABASE_SERVICE_KEY=sb_secret_...
   ```

4. Run the application:
   ```bash
   python dsmtw.py
   ```

5. Open your browser at `http://localhost:10965`

### Tests

```bash
pip install -r requirements-dev.txt
python -m pytest
```

Tests run on every pull request (GitHub Actions).

## 🎨 Customization

- **Styling**: Modify CSS in `app/static/css/`
- **Sounds**: Replace audio files in `app/static/sounds/`
- **Game logic**: Edit Python files in `erik/` and `gameshow/`

## 📦 Project Structure

```
├── app/                    # Flask application
│   ├── main/              # Routes and socket events
│   ├── question_store.py  # All Supabase reads and writes
│   ├── static/            # CSS, JS, sounds, images
│   └── templates/         # HTML templates
├── erik/                  # Game logic (De Slimste Mens)
├── quizmaster/            # Round playbooks and question set checker
├── gameshow/              # Base gameshow framework
├── supabase/migrations/   # Database schema changes
└── requirements.txt       # Python dependencies
```

## 🤝 Contributing

Contributions are welcome! Feel free to:
- Report bugs
- Suggest new features
- Submit pull requests
- Create custom question sets

## 📄 License

This project is open source and available under the MIT License.

## 🙏 Credits

- Original concept: [AntheSevenants](https://github.com/AntheSevenants/dsmtw)
- Based on the Belgian TV show "De Slimste Mens Ter Wereld"

---

**Enjoy hosting your own game show! 🎉**
- On [this location](https://drive.google.com/drive/folders/12WWNlmYh9vjv9atfELKr7bAB-YRkfpPX?usp=drive_link) you can find some open sourced questions and assets. **Please note that you need to create own videos for the "Open Deur" round.**

## Start The Game

Open up the application by: `python3 dsmtw.py listen [PATH OF QUESTIONS] [LIST OF PLAYERS]`. If you want to open up the default questions, this command should work: `python3 dsmtw.py listen "./default" "Alfred,Marie,Carla"`
