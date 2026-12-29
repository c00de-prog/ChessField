# ♟ ChessField




\


**ChessField** is an open-source desktop chess application built with Python, Pygame Community Edition, and python-chess.

It combines traditional chess gameplay, Stockfish-powered analysis, and modern AI-assisted chess coaching in a clean desktop interface.

## Features

### Chess Gameplay

- Local Player vs Player mode
- Player vs Stockfish mode
- Player vs LLM mode
- Configurable Stockfish Elo rating
- White and Black side selection
- Adjustable bot response delay
- Custom chess clocks and increments
- Legal move indicators
- Automatic pawn promotion
- Check and checkmate detection
- Interactive move history
- Position replay and navigation

### Game Analysis

- Live move evaluation powered by Stockfish
- Move classification:
  - Best
  - Excellent
  - Good
  - Inaccuracy
  - Mistake
  - Blunder
- Endgame statistics
- Game result summary

### AI Chess Coach

ChessField integrates multiple AI providers to help players improve their chess skills.

Supported providers:

| Provider         | Connection |
| ---------------- | ---------- |
| OpenAI           | Cloud API  |
| Google Gemini    | Cloud API  |
| Anthropic Claude | Cloud API  |
| Ollama           | Local LLM  |

AI features include:

- Interactive chess coaching
- Game analysis and explanations
- Personalized recommendations
- Custom model selection
- Beginner, Club, and Advanced coaching levels
- Playing against language models
- Legal move validation
- Local AI support through Ollama

AI-generated recommendations may occasionally be inaccurate. Stockfish is recommended for precise chess analysis.

## Security and Privacy

ChessField uses a Bring Your Own Key (BYOK) architecture.

- API keys are stored using the operating system's credential manager through Keyring.
- API keys are not intentionally stored in project configuration files.
- API keys are masked in the interface.
- Cloud API requests use HTTPS.
- Local Ollama models can operate without a cloud API key.

When using cloud AI providers, chess positions, move history, and prompts may be sent to the selected provider.

## Supported Operating Systems

| Operating System | Status        |
| ---------------- | ------------- |
| Windows 10       | Supported     |
| Windows 11       | Supported     |
| macOS            | Experimental  |
| Linux            | Experimental  |
| Android          | Not supported |
| iOS              | Not supported |

ChessField is currently developed primarily for Windows. macOS and Linux require platform-specific Stockfish configuration and compatibility testing.

## Installation

### 1. Install Python

Python 3.10 or newer is recommended.

Download Python from:

[https://www.python.org/downloads/](https://www.python.org/downloads/)

### 2. Download the project

Clone this repository or download it as a ZIP archive.

Open a terminal inside the ChessField directory.

### 3. Install dependencies

`pip install -r requirements.txt`

### 4. Install Stockfish

Download Stockfish from its official website:

[https://stockfishchess.org/download/](https://stockfishchess.org/download/)

On Windows, place the executable in the following location:

`engine/stockfish.exe`

### 5. Run ChessField

`python main.py`

## Local AI with Ollama

Ollama allows you to use local language models without a cloud API key.

Download Ollama:

[https://ollama.com/](https://ollama.com/)

Download a model:

`ollama pull llama3.2`

Start the Ollama service if it is not already running:

`ollama serve`

Select Ollama in the ChessField AI settings and enter the installed model name.

Local AI performance depends on your computer's hardware and selected model.

## Technologies

- Python
- Pygame Community Edition
- python-chess
- Stockfish
- Requests
- Keyring
- OpenAI API
- Google Gemini API
- Anthropic API
- Ollama

## Project Structure

- `main.py` — Main application and game interface
- `chessfield_ai.py` — AI integration and coaching
- `requirements.txt` — Python dependencies
- `assets/` — Chess pieces and graphical resources
- `engine/` — Stockfish chess engine
- `.gitignore` — Git exclusion rules
- `README.md` — Project documentation

## Roadmap

- [ ] Improved AI coaching interface
- [ ] AI provider logos
- [ ] Opening explorer
- [ ] Puzzle and training mode
- [ ] PGN import and export
- [ ] Game history database
- [ ] Online multiplayer
- [ ] Custom board themes
- [ ] Native Linux support
- [ ] Native macOS support
- [ ] Standalone desktop builds

## Contributing

Contributions, suggestions, and bug reports are welcome.

Feel free to open an issue or submit a pull request.

## License

See the repository's LICENSE file for licensing terms, if provided.

Third-party components are subject to their respective licenses.

## Acknowledgements

- Stockfish
- python-chess
- Pygame Community Edition
- Ollama
- OpenAI
- Google
- Anthropic

---

**ChessField — Play. Analyze. Learn. Improve.**
> [!WARNING]
> ChessField is currently in active development and has only been tested
> on the developer's computer. Compatibility with other hardware and
> operating systems is not guaranteed. Bugs and unexpected behavior may occur.
> Please report any issues through GitHub Issues.
