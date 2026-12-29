import os
import sys
import threading
import queue
import pygame
import chess
import chess.engine
from chessfield_ai import (
    AssistantError,
    ask_assistant,
    build_coach_prompt,
    get_masked_api_key,
    default_model,
    model_options,
    provider_name,
    save_api_key,
)

pygame.init()
screen = pygame.display.set_mode((924, 640), pygame.RESIZABLE)
pygame.display.set_caption("ChessField")
clock = pygame.time.Clock()
window = pygame.Window.from_display_module()
window.minimum_size = (924, 640)
window.maximize()

# Palette
BG = (35, 38, 45)
PANEL = (32, 34, 40)
PANEL_TOP = (26, 28, 33)
BUTTON = (49, 53, 62)
BUTTON_ACTIVE = (58, 115, 75)
TEXT = (240, 242, 245)
MUTED = (145, 150, 160)
LIGHT = (238, 214, 177)
DARK = (184, 139, 94)
LAST_LIGHT = (246, 246, 130)
LAST_DARK = (186, 202, 68)

coord_font = pygame.font.SysFont("arial", 15, bold=True)
title_font = pygame.font.SysFont("arial", 30, bold=True)
header_font = pygame.font.SysFont("arial", 21, bold=True)
ui_font = pygame.font.SysFont("arial", 19, bold=True)
small_font = pygame.font.SysFont("arial", 16)
piece_font = pygame.font.SysFont("segoeuisymbol", 48)

PIECE_FILES = {
    "P": "wP.svg", "N": "wN.svg", "B": "wB.svg", "R": "wR.svg", "Q": "wQ.svg", "K": "wK.svg",
    "p": "bP.svg", "n": "bN.svg", "b": "bB.svg", "r": "bR.svg", "q": "bQ.svg", "k": "bK.svg",
}
ASSET_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
ENGINE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "engine", "stockfish.exe")
scaled_pieces = {}
cached_piece_size = 0

# Settings page state
page = "setup"
mode = "pvp"                  # pvp, bot (Stockfish), or llm
bot_elo = 1350
human_color = chess.WHITE
bot_delay_seconds = 1.0
bot_move_at = 0
timer_minutes = 5
increment_seconds = 0
clock_presets = [(3, 2), (5, 0), (10, 0), (15, 10)]
preset_index = 1

# AI settings and chat state. API keys are never written to this file.
ai_providers = ["openai", "gemini", "claude", "ollama"]
ai_provider = "openai"
ai_model = default_model(ai_provider)
ai_key_input = ""
ai_key_focused = False
ai_model_focused = False
ai_key_mask = "Not checked"
ai_status = ""
ai_chat_input = ""
ai_chat_focused = False
ai_chat_messages = []
ai_request_pending = False
ai_result_queue = queue.Queue()
llm_status = ""
coach_levels = ["beginner", "club", "advanced"]
coach_level = "club"

# Game state
board = chess.Board()
game_moves = []               # chess.Move objects, kept for replay/navigation
move_sans = []                # readable SAN entries shown in the move list
view_ply = 0                  # 0 = initial position, len(game_moves) = live position
remaining = [300.0, 300.0]    # seconds, indexed by chess.WHITE / chess.BLACK
clock_increment = 0
last_clock_tick = pygame.time.get_ticks()
timeout_winner = None
engine = None
bot_pending = False
selected_sq = None
flash_sq = None
flash_until = 0

# Click targets are refreshed during drawing and used on the next event pass.
setup_rects = {}
game_rects = {}
ai_rects = {}
history_rects = []
result_button_rect = pygame.Rect(0, 0, 0, 0)
move_feedback = []
analysis_epoch = 0
analysis_queue = queue.Queue()
analysis_thread = None


def refresh_ai_key_mask():
    global ai_key_mask
    try:
        ai_key_mask = get_masked_api_key(ai_provider)
    except AssistantError:
        ai_key_mask = "Credential store unavailable"


def submit_ai_request(prompt, instructions=None, purpose="chat", expected_fen=None):
    """Run the provider request off the Pygame thread so the UI stays responsive."""
    global ai_request_pending
    if ai_request_pending:
        return
    ai_request_pending = True
    chosen_provider = ai_provider
    chosen_model = ai_model

    def worker():
        try:
            if instructions is None:
                answer = ask_assistant(prompt, chosen_provider, model=chosen_model)
            else:
                answer = ask_assistant(prompt, chosen_provider, model=chosen_model, instructions=instructions)
            ai_result_queue.put((purpose, expected_fen, True, answer))
        except AssistantError as error:
            ai_result_queue.put((purpose, expected_fen, False, str(error)))
        except Exception:
            # Do not expose request objects, exception details, or credentials.
            ai_result_queue.put((purpose, expected_fen, False, "The AI request failed. Check settings and try again."))

    threading.Thread(target=worker, daemon=True).start()


def request_llm_move():
    legal_uci = [move.uci() for move in board.legal_moves]
    if not legal_uci:
        return
    side = "White" if board.turn == chess.WHITE else "Black"
    prompt = (
        f"You are playing a legal chess game as {side}. Choose exactly one move from the legal UCI list.\n"
        f"Current position FEN: {board.fen()}\n"
        f"Moves so far (SAN): {game_pgn_text() or '(game start)'}\n"
        f"Legal moves (UCI): {', '.join(legal_uci)}\n"
        "Reply with only one exact UCI move copied from that legal list. No punctuation, explanation, or markdown."
    )
    instructions = (
        "You are a chess player. Select one move only from the supplied legal UCI move list. "
        "Never invent a move. Output only the exact UCI token."
    )
    submit_ai_request(prompt, instructions, purpose="llm_move", expected_fen=board.fen())


def cycle_ai_model(step):
    global ai_model
    choices = model_options(ai_provider)
    try:
        index = choices.index(ai_model)
    except ValueError:
        index = 0
    ai_model = choices[(index + step) % len(choices)]


def game_pgn_text():
    """Create a compact numbered move list for the AI coach."""
    rows = []
    for index in range(0, len(move_sans), 2):
        white = move_sans[index]
        black = move_sans[index + 1] if index + 1 < len(move_sans) else ""
        rows.append(f"{index // 2 + 1}. {white} {black}".strip())
    return " ".join(rows)


def draw_wrapped_text(surface, text, font, color, rect, line_gap=4, max_lines=None):
    words = str(text).split()
    lines = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if current and font.size(candidate)[0] > rect.width:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)
    if max_lines is not None and len(lines) > max_lines:
        lines = lines[:max_lines]
        if lines:
            lines[-1] = lines[-1].rstrip(".") + "..."
    y = rect.top
    for line in lines:
        if y + font.get_linesize() > rect.bottom:
            break
        surface.blit(font.render(line, True, color), (rect.left, y))
        y += font.get_linesize() + line_gap


def draw_text(surface, text, font, color, pos, anchor="topleft"):
    rendered = font.render(str(text), True, color)
    rect = rendered.get_rect(**{anchor: pos})
    surface.blit(rendered, rect)
    return rect


def draw_button(surface, rect, label, active=False, font=ui_font):
    pygame.draw.rect(surface, BUTTON_ACTIVE if active else BUTTON, rect, border_radius=8)
    rendered = font.render(label, True, TEXT)
    surface.blit(rendered, rendered.get_rect(center=rect.center))


def close_engine():
    global engine
    if engine is not None:
        try:
            engine.quit()
        except (chess.engine.EngineError, OSError):
            pass
        engine = None


def start_game():
    global board, game_moves, move_sans, view_ply, remaining
    global clock_increment, last_clock_tick, timeout_winner, engine
    global page, selected_sq, bot_pending, bot_move_at, analysis_epoch
    global llm_status

    close_engine()
    board = chess.Board()
    game_moves = []
    move_sans = []
    view_ply = 0
    timeout_winner = None
    selected_sq = None
    bot_pending = False
    llm_status = ""
    analysis_epoch += 1
    move_feedback.clear()

    if mode == "pvp":
        remaining = [float(timer_minutes * 60), float(timer_minutes * 60)]
        clock_increment = increment_seconds
    elif mode == "bot":
        remaining = [0.0, 0.0]
        clock_increment = 0
        try:
            engine = chess.engine.SimpleEngine.popen_uci(ENGINE_PATH)
            if "UCI_LimitStrength" in engine.options:
                engine.configure({"UCI_LimitStrength": True})
            if "UCI_Elo" in engine.options:
                elo_option = engine.options["UCI_Elo"]
                elo = max(elo_option.min, min(bot_elo, elo_option.max))
                engine.configure({"UCI_Elo": elo})
        except (OSError, chess.engine.EngineError) as error:
            close_engine()
            setup_error = f"Could not start Stockfish: {error}"
            page = "setup"
            return setup_error
    else:
        remaining = [0.0, 0.0]
        clock_increment = 0

    last_clock_tick = pygame.time.get_ticks()
    bot_pending = mode in ("bot", "llm") and board.turn != human_color
    bot_move_at = last_clock_tick + int(bot_delay_seconds * 1000)
    page = "game"
    return None


def viewed_board():
    shown = chess.Board()
    for move in game_moves[:view_ply]:
        shown.push(move)
    return shown


def analysis_worker():
    """Analyze each played move on a background thread with one Stockfish process."""
    local_engine = None
    while True:
        job = analysis_queue.get()
        if job is None:
            break
        epoch, index, before_fen, after_fen, mover, played_uci = job
        label = "Unavailable"
        try:
            if local_engine is None:
                local_engine = chess.engine.SimpleEngine.popen_uci(ENGINE_PATH)
            before_board = chess.Board(before_fen)
            after_board = chess.Board(after_fen)
            before_info = local_engine.analyse(before_board, chess.engine.Limit(time=0.04))
            after_info = local_engine.analyse(after_board, chess.engine.Limit(time=0.04))
            before_score = before_info["score"].pov(mover).score(mate_score=100000)
            after_score = after_info["score"].pov(mover).score(mate_score=100000)
            loss = before_score - after_score
            pv = before_info.get("pv", [])
            best_uci = pv[0].uci() if pv else None
            if best_uci == played_uci:
                label = "Best"
            elif loss <= 20:
                label = "Excellent"
            elif loss <= 50:
                label = "Good"
            elif loss <= 100:
                label = "Inaccuracy"
            elif loss <= 200:
                label = "Mistake"
            else:
                label = "Blunder"
        except (OSError, chess.engine.EngineError, KeyError, AttributeError, ValueError):
            if local_engine is not None:
                try:
                    local_engine.quit()
                except (chess.engine.EngineError, OSError):
                    pass
                local_engine = None
        if epoch == analysis_epoch and index < len(move_feedback):
            move_feedback[index] = label
    if local_engine is not None:
        try:
            local_engine.quit()
        except (chess.engine.EngineError, OSError):
            pass


def add_move(move):
    global view_ply, analysis_thread
    before_fen = board.fen()
    mover = board.turn
    san = board.san(move)
    game_moves.append(move)
    move_sans.append(san)
    board.push(move)
    after_fen = board.fen()
    view_ply = len(game_moves)
    move_index = len(move_feedback)
    move_feedback.append("Analyzing...")
    if analysis_thread is None or not analysis_thread.is_alive():
        analysis_thread = threading.Thread(target=analysis_worker, daemon=True)
        analysis_thread.start()
    analysis_queue.put((analysis_epoch, move_index, before_fen, after_fen, mover, move.uci()))


def get_layout(width, height):
    menu_w = 150
    pad = 20
    board_x = menu_w + pad
    board_area = max(8, width - board_x - 310)
    sq = max(1, min(board_area, height - pad * 2) // 8)
    board_px = sq * 8
    board_y = (height - board_px) // 2
    panel_x = board_x + board_px + pad
    panel_w = max(0, width - panel_x)
    return menu_w, pad, board_x, board_y, sq, board_px, panel_x, panel_w


running = True
while running:
    now = pygame.time.get_ticks()
    width, height = screen.get_size()
    menu_w, pad, board_x, board_y, sq_size, board_px, panel_x, panel_w = get_layout(width, height)

    while not ai_result_queue.empty():
        purpose, expected_fen, succeeded, reply = ai_result_queue.get_nowait()
        ai_request_pending = False
        if purpose == "llm_move":
            bot_pending = False
            if succeeded and mode == "llm" and board.turn != human_color and board.fen() == expected_fen:
                try:
                    move_token = reply.strip().splitlines()[0].strip().strip("`").split()[0]
                    llm_move = chess.Move.from_uci(move_token)
                    if llm_move not in board.legal_moves:
                        raise ValueError
                    played_san = board.san(llm_move)
                    add_move(llm_move)
                    llm_status = f"{provider_name(ai_provider)} played {played_san}"
                except (ValueError, IndexError, chess.InvalidMoveError, chess.IllegalMoveError):
                    llm_status = "LLM returned an invalid move. Click Retry LLM."
            else:
                llm_status = reply if not succeeded else "LLM move was cancelled because the position changed."
        else:
            ai_chat_messages.append(("assistant", reply))

    # Advance the two-player chess clock. It keeps running while reviewing old moves.
    elapsed = max(0, now - last_clock_tick) / 1000.0
    last_clock_tick = now
    if page == "game" and mode == "pvp" and timeout_winner is None and not board.is_game_over():
        active_color = board.turn
        remaining[active_color] -= elapsed
        if remaining[active_color] <= 0:
            remaining[active_color] = 0
            timeout_winner = not active_color

    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            running = False
            continue

        if event.type == pygame.VIDEORESIZE:
            screen = pygame.display.set_mode(event.size, pygame.RESIZABLE)
            continue

        if event.type == pygame.TEXTINPUT:
            if page == "ai_settings" and ai_key_focused:
                ai_key_input += event.text
            elif page == "ai_settings" and ai_model_focused:
                ai_model = (ai_model + event.text)[:120]
            elif page == "ai_chat" and ai_chat_focused:
                ai_chat_input += event.text
            continue

        if event.type == pygame.KEYDOWN:
            if page == "ai_settings":
                if event.key == pygame.K_ESCAPE:
                    ai_key_focused = False
                    ai_model_focused = False
                    pygame.key.stop_text_input()
                elif event.key == pygame.K_BACKSPACE and ai_key_focused:
                    ai_key_input = ai_key_input[:-1]
                elif event.key == pygame.K_BACKSPACE and ai_model_focused:
                    ai_model = ai_model[:-1]
                elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER) and ai_key_focused:
                    try:
                        save_api_key(ai_provider, ai_key_input)
                        ai_key_input = ""
                        ai_key_focused = False
                        pygame.key.stop_text_input()
                        ai_status = "Key saved in the OS credential store."
                        refresh_ai_key_mask()
                    except AssistantError as error:
                        ai_status = str(error)
                elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER) and ai_model_focused:
                    ai_model_focused = False
                    pygame.key.stop_text_input()
                continue
            if page == "ai_chat":
                if event.key == pygame.K_ESCAPE:
                    ai_chat_focused = False
                    pygame.key.stop_text_input()
                elif event.key == pygame.K_BACKSPACE and ai_chat_focused:
                    ai_chat_input = ai_chat_input[:-1]
                elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER) and ai_chat_focused:
                    message = ai_chat_input.strip()
                    if message and not ai_request_pending:
                        ai_chat_messages.append(("you", message))
                        ai_chat_input = ""
                        ai_chat_focused = False
                        pygame.key.stop_text_input()
                        history = "\n".join(
                            f"{role}: {text}" for role, text in ai_chat_messages[-8:]
                        )
                        submit_ai_request(history)
                continue

        if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
            continue

        pos = event.pos
        if page == "ai_settings":
            if ai_rects.get("back", pygame.Rect(0, 0, 0, 0)).collidepoint(pos):
                ai_key_focused = False
                ai_model_focused = False
                pygame.key.stop_text_input()
                page = "setup"
            elif ai_rects.get("provider_prev", pygame.Rect(0, 0, 0, 0)).collidepoint(pos):
                ai_provider = ai_providers[(ai_providers.index(ai_provider) - 1) % len(ai_providers)]
                ai_model = default_model(ai_provider)
                ai_key_input = ""
                ai_status = ""
                ai_key_focused = False
                ai_model_focused = False
                pygame.key.stop_text_input()
                refresh_ai_key_mask()
            elif ai_rects.get("provider_next", pygame.Rect(0, 0, 0, 0)).collidepoint(pos):
                ai_provider = ai_providers[(ai_providers.index(ai_provider) + 1) % len(ai_providers)]
                ai_model = default_model(ai_provider)
                ai_key_input = ""
                ai_status = ""
                ai_key_focused = False
                ai_model_focused = False
                pygame.key.stop_text_input()
                refresh_ai_key_mask()
            elif ai_rects.get("model_prev", pygame.Rect(0, 0, 0, 0)).collidepoint(pos):
                ai_model_focused = False
                pygame.key.stop_text_input()
                cycle_ai_model(-1)
            elif ai_rects.get("model_next", pygame.Rect(0, 0, 0, 0)).collidepoint(pos):
                ai_model_focused = False
                pygame.key.stop_text_input()
                cycle_ai_model(1)
            elif ai_rects.get("model_input", pygame.Rect(0, 0, 0, 0)).collidepoint(pos):
                ai_key_focused = False
                ai_model_focused = True
                pygame.key.start_text_input()
            elif ai_rects.get("key_input", pygame.Rect(0, 0, 0, 0)).collidepoint(pos):
                ai_model_focused = False
                ai_key_focused = True
                pygame.key.start_text_input()
            elif ai_rects.get("save_key", pygame.Rect(0, 0, 0, 0)).collidepoint(pos):
                try:
                    save_api_key(ai_provider, ai_key_input)
                    ai_key_input = ""
                    ai_key_focused = False
                    pygame.key.stop_text_input()
                    ai_status = "Key saved in the OS credential store."
                    refresh_ai_key_mask()
                except AssistantError as error:
                    ai_status = str(error)
            elif ai_rects.get("open_chat", pygame.Rect(0, 0, 0, 0)).collidepoint(pos):
                ai_key_focused = False
                ai_model_focused = False
                pygame.key.stop_text_input()
                page = "ai_chat"
            continue

        if page == "ai_chat":
            if ai_rects.get("back", pygame.Rect(0, 0, 0, 0)).collidepoint(pos):
                ai_chat_focused = False
                pygame.key.stop_text_input()
                page = "ai_settings"
            elif ai_rects.get("chat_input", pygame.Rect(0, 0, 0, 0)).collidepoint(pos):
                ai_chat_focused = True
                pygame.key.start_text_input()
            elif ai_rects.get("send", pygame.Rect(0, 0, 0, 0)).collidepoint(pos):
                message = ai_chat_input.strip()
                if message and not ai_request_pending:
                    ai_chat_messages.append(("you", message))
                    ai_chat_input = ""
                    ai_chat_focused = False
                    pygame.key.stop_text_input()
                    history = "\n".join(
                        f"{role}: {text}" for role, text in ai_chat_messages[-8:]
                    )
                    submit_ai_request(history)
            elif ai_rects.get("coach", pygame.Rect(0, 0, 0, 0)).collidepoint(pos):
                if move_sans and not ai_request_pending:
                    try:
                        instructions, prompt = build_coach_prompt(game_pgn_text(), coach_level)
                        ai_chat_messages.append(("you", f"Review my game ({coach_level} level)."))
                        submit_ai_request(prompt, instructions)
                    except AssistantError as error:
                        ai_chat_messages.append(("assistant", str(error)))
            elif ai_rects.get("level_prev", pygame.Rect(0, 0, 0, 0)).collidepoint(pos):
                coach_level = coach_levels[(coach_levels.index(coach_level) - 1) % len(coach_levels)]
            elif ai_rects.get("level_next", pygame.Rect(0, 0, 0, 0)).collidepoint(pos):
                coach_level = coach_levels[(coach_levels.index(coach_level) + 1) % len(coach_levels)]
            continue

        if page == "game" and game_rects.get("ai", pygame.Rect(0, 0, 0, 0)).collidepoint(pos):
            ai_status = ""
            refresh_ai_key_mask()
            page = "ai_chat"
            continue
        if page == "game" and game_rects.get("retry_llm", pygame.Rect(0, 0, 0, 0)).collidepoint(pos):
            if mode == "llm" and board.turn != human_color and not ai_request_pending:
                llm_status = ""
                bot_pending = True
                bot_move_at = now
            continue

        if page == "setup":
            if setup_rects.get("pvp", pygame.Rect(0, 0, 0, 0)).collidepoint(pos):
                mode = "pvp"
            elif setup_rects.get("bot", pygame.Rect(0, 0, 0, 0)).collidepoint(pos):
                mode = "bot"
            elif setup_rects.get("llm", pygame.Rect(0, 0, 0, 0)).collidepoint(pos):
                mode = "llm"
            elif mode == "bot" and setup_rects.get("elo_down", pygame.Rect(0, 0, 0, 0)).collidepoint(pos):
                bot_elo = max(800, bot_elo - 100)
            elif mode == "bot" and setup_rects.get("elo_up", pygame.Rect(0, 0, 0, 0)).collidepoint(pos):
                bot_elo = min(2400, bot_elo + 100)
            elif mode in ("bot", "llm") and setup_rects.get("side_white", pygame.Rect(0, 0, 0, 0)).collidepoint(pos):
                human_color = chess.WHITE
            elif mode in ("bot", "llm") and setup_rects.get("side_black", pygame.Rect(0, 0, 0, 0)).collidepoint(pos):
                human_color = chess.BLACK
            elif mode in ("bot", "llm") and setup_rects.get("delay_down", pygame.Rect(0, 0, 0, 0)).collidepoint(pos):
                bot_delay_seconds = max(0.0, round(bot_delay_seconds - 0.5, 1))
            elif mode in ("bot", "llm") and setup_rects.get("delay_up", pygame.Rect(0, 0, 0, 0)).collidepoint(pos):
                bot_delay_seconds = min(10.0, round(bot_delay_seconds + 0.5, 1))
            elif mode == "llm" and setup_rects.get("configure_llm", pygame.Rect(0, 0, 0, 0)).collidepoint(pos):
                ai_status = ""
                refresh_ai_key_mask()
                page = "ai_settings"
            elif mode == "pvp" and setup_rects.get("preset_prev", pygame.Rect(0, 0, 0, 0)).collidepoint(pos):
                preset_index = (preset_index - 1) % len(clock_presets)
                timer_minutes, increment_seconds = clock_presets[preset_index]
            elif mode == "pvp" and setup_rects.get("preset_next", pygame.Rect(0, 0, 0, 0)).collidepoint(pos):
                preset_index = (preset_index + 1) % len(clock_presets)
                timer_minutes, increment_seconds = clock_presets[preset_index]
            elif mode == "pvp" and setup_rects.get("min_down", pygame.Rect(0, 0, 0, 0)).collidepoint(pos):
                timer_minutes = max(1, timer_minutes - 1)
                preset_index = -1
            elif mode == "pvp" and setup_rects.get("min_up", pygame.Rect(0, 0, 0, 0)).collidepoint(pos):
                timer_minutes = min(180, timer_minutes + 1)
                preset_index = -1
            elif mode == "pvp" and setup_rects.get("inc_down", pygame.Rect(0, 0, 0, 0)).collidepoint(pos):
                increment_seconds = max(0, increment_seconds - 1)
                preset_index = -1
            elif mode == "pvp" and setup_rects.get("inc_up", pygame.Rect(0, 0, 0, 0)).collidepoint(pos):
                increment_seconds = min(60, increment_seconds + 1)
                preset_index = -1
            elif setup_rects.get("start", pygame.Rect(0, 0, 0, 0)).collidepoint(pos):
                setup_error = start_game()
            elif setup_rects.get("ai", pygame.Rect(0, 0, 0, 0)).collidepoint(pos):
                ai_status = ""
                refresh_ai_key_mask()
                page = "ai_settings"
            continue

        # Result dialog action
        if result_button_rect.collidepoint(pos) and (board.is_checkmate() or timeout_winner is not None):
            close_engine()
            page = "setup"
            continue

        # In-game controls
        if game_rects.get("back", pygame.Rect(0, 0, 0, 0)).collidepoint(pos):
            view_ply = max(0, view_ply - 1)
            selected_sq = None
            continue
        if game_rects.get("forward", pygame.Rect(0, 0, 0, 0)).collidepoint(pos):
            view_ply = min(len(game_moves), view_ply + 1)
            selected_sq = None
            continue
        if game_rects.get("live", pygame.Rect(0, 0, 0, 0)).collidepoint(pos):
            view_ply = len(game_moves)
            selected_sq = None
            continue
        if game_rects.get("new", pygame.Rect(0, 0, 0, 0)).collidepoint(pos):
            close_engine()
            page = "setup"
            continue

        # Click on a move row to view the position after that move.
        clicked_row = False
        for rect, ply in history_rects:
            if rect.collidepoint(pos):
                view_ply = ply
                selected_sq = None
                clicked_row = True
                break
        if clicked_row:
            continue

        # Board input is disabled while reviewing a non-live position or after game end.
        if view_ply != len(game_moves) or board.is_game_over() or timeout_winner is not None:
            continue
        if mode in ("bot", "llm") and board.turn != human_color:
            continue
        x, y = pos
        col = (x - board_x) // sq_size
        row = (y - board_y) // sq_size
        if not (0 <= col < 8 and 0 <= row < 8):
            continue
        sq = chess.square(col, 7 - row)

        if selected_sq is None:
            piece = board.piece_at(sq)
            if piece is not None and piece.color == board.turn:
                selected_sq = sq
        else:
            target_piece = board.piece_at(sq)
            if target_piece is not None and target_piece.color == board.turn:
                selected_sq = sq
            else:
                piece = board.piece_at(selected_sq)
                if piece is None:
                    selected_sq = None
                    continue
                move = chess.Move(selected_sq, sq)
                if piece.piece_type == chess.PAWN and chess.square_rank(sq) in (0, 7):
                    last_rank = 7 if piece.color == chess.WHITE else 0
                    if chess.square_rank(sq) == last_rank:
                        move = chess.Move(selected_sq, sq, promotion=chess.QUEEN)
                if move in board.legal_moves:
                    mover = board.turn
                    add_move(move)
                    if mode == "pvp":
                        remaining[mover] += clock_increment
                    selected_sq = None
                    if mode in ("bot", "llm"):
                        bot_pending = True
                        bot_move_at = now + int(bot_delay_seconds * 1000)
                else:
                    flash_sq = sq
                    flash_until = now + 300
                    selected_sq = None

    # Play one Stockfish reply after the human move.
    if (page == "game" and mode == "bot" and bot_pending and engine is not None
            and now >= bot_move_at and board.turn != human_color and not board.is_game_over()):
        try:
            result = engine.play(board, chess.engine.Limit(time=0.08, depth=8))
            if result.move is not None:
                add_move(result.move)
        except chess.engine.EngineError:
            pass
        bot_pending = False

    if (page == "game" and mode == "llm" and bot_pending and not ai_request_pending
            and now >= bot_move_at and board.turn != human_color and not board.is_game_over()):
        bot_pending = False
        llm_status = f"Thinking with {ai_model}..."
        request_llm_move()

    width, height = screen.get_size()
    menu_w, pad, board_x, board_y, sq_size, board_px, panel_x, panel_w = get_layout(width, height)
    screen.fill(BG)
    setup_rects = {}
    game_rects = {}
    ai_rects = {}
    history_rects = []

    if page == "setup":
        draw_text(screen, "ChessField", title_font, TEXT, (width // 2, 70), "midtop")
        draw_text(screen, "Game setup", header_font, MUTED, (width // 2, 120), "midtop")
        setup_rects["ai"] = pygame.Rect(width - 175, 24, 150, 42)
        draw_button(screen, setup_rects["ai"], "AI Assistant", False, small_font)

        center_x = width // 2
        setup_rects["pvp"] = pygame.Rect(center_x - 282, 175, 180, 48)
        setup_rects["bot"] = pygame.Rect(center_x - 90, 175, 180, 48)
        setup_rects["llm"] = pygame.Rect(center_x + 102, 175, 180, 48)
        draw_button(screen, setup_rects["pvp"], "Player vs Player", mode == "pvp")
        draw_button(screen, setup_rects["bot"], "Stockfish", mode == "bot")
        draw_button(screen, setup_rects["llm"], "Play vs LLM", mode == "llm")

        if mode == "bot":
            draw_text(screen, "Stockfish strength (Elo)", ui_font, TEXT, (center_x, 245), "midtop")
            setup_rects["elo_down"] = pygame.Rect(center_x - 140, 282, 50, 42)
            setup_rects["elo_up"] = pygame.Rect(center_x + 90, 282, 50, 42)
            draw_button(screen, setup_rects["elo_down"], "−")
            draw_button(screen, setup_rects["elo_up"], "+")
            draw_text(screen, bot_elo, title_font, TEXT, (center_x, 303), "center")

            draw_text(screen, "Choose your side", ui_font, TEXT, (center_x, 350), "midtop")
            setup_rects["side_white"] = pygame.Rect(center_x - 180, 388, 160, 42)
            setup_rects["side_black"] = pygame.Rect(center_x + 20, 388, 160, 42)
            draw_button(screen, setup_rects["side_white"], "White", human_color == chess.WHITE)
            draw_button(screen, setup_rects["side_black"], "Black", human_color == chess.BLACK)

            draw_text(screen, "Bot reply delay", ui_font, TEXT, (center_x, 452), "midtop")
            setup_rects["delay_down"] = pygame.Rect(center_x - 130, 488, 46, 40)
            setup_rects["delay_up"] = pygame.Rect(center_x + 84, 488, 46, 40)
            draw_button(screen, setup_rects["delay_down"], "−")
            draw_button(screen, setup_rects["delay_up"], "+")
            draw_text(screen, f"{bot_delay_seconds:.1f} sec", ui_font, TEXT, (center_x, 508), "center")
            draw_text(screen, "Place Stockfish in the engine folder.", small_font, MUTED, (center_x, 545), "midtop")
        elif mode == "llm":
            draw_text(screen, "Your LLM opponent", ui_font, TEXT, (center_x, 244), "midtop")
            draw_text(screen, f"{provider_name(ai_provider)} · {ai_model}", small_font, MUTED, (center_x, 278), "midtop")
            setup_rects["configure_llm"] = pygame.Rect(center_x - 115, 306, 230, 40)
            draw_button(screen, setup_rects["configure_llm"], "Choose model / API key", False, small_font)

            draw_text(screen, "Choose your side", ui_font, TEXT, (center_x, 370), "midtop")
            setup_rects["side_white"] = pygame.Rect(center_x - 180, 405, 160, 42)
            setup_rects["side_black"] = pygame.Rect(center_x + 20, 405, 160, 42)
            draw_button(screen, setup_rects["side_white"], "White", human_color == chess.WHITE)
            draw_button(screen, setup_rects["side_black"], "Black", human_color == chess.BLACK)

            draw_text(screen, "LLM reply delay", ui_font, TEXT, (center_x, 470), "midtop")
            setup_rects["delay_down"] = pygame.Rect(center_x - 130, 503, 46, 40)
            setup_rects["delay_up"] = pygame.Rect(center_x + 84, 503, 46, 40)
            draw_button(screen, setup_rects["delay_down"], "−")
            draw_button(screen, setup_rects["delay_up"], "+")
            draw_text(screen, f"{bot_delay_seconds:.1f} sec", ui_font, TEXT, (center_x, 523), "center")
            if ai_provider == "ollama":
                draw_text(screen, "Start Ollama locally and pull this model first.", small_font, MUTED, (center_x, 560), "midtop")
        else:
            draw_text(screen, "Time control (Player vs Player only)", ui_font, TEXT, (center_x, 250), "midtop")
            setup_rects["preset_prev"] = pygame.Rect(center_x - 175, 288, 48, 42)
            setup_rects["preset_next"] = pygame.Rect(center_x + 127, 288, 48, 42)
            draw_button(screen, setup_rects["preset_prev"], "◀")
            draw_button(screen, setup_rects["preset_next"], "▶")
            draw_text(screen, f"{timer_minutes} min + {increment_seconds} sec", title_font, TEXT, (center_x, 309), "center")
            draw_text(screen, "Choose a preset or customize the values below.", small_font, MUTED, (center_x, 342), "midtop")

            draw_text(screen, "Minutes", small_font, TEXT, (center_x - 112, 405), "midtop")
            draw_text(screen, "Increment per move (sec)", small_font, TEXT, (center_x + 125, 405), "midtop")
            setup_rects["min_down"] = pygame.Rect(center_x - 190, 438, 42, 38)
            setup_rects["min_up"] = pygame.Rect(center_x - 92, 438, 42, 38)
            setup_rects["inc_down"] = pygame.Rect(center_x + 48, 438, 42, 38)
            setup_rects["inc_up"] = pygame.Rect(center_x + 205, 438, 42, 38)
            draw_button(screen, setup_rects["min_down"], "−")
            draw_button(screen, setup_rects["min_up"], "+")
            draw_button(screen, setup_rects["inc_down"], "−")
            draw_button(screen, setup_rects["inc_up"], "+")
            draw_text(screen, timer_minutes, ui_font, TEXT, (center_x - 120, 457), "center")
            draw_text(screen, increment_seconds, ui_font, TEXT, (center_x + 125, 457), "center")

        setup_rects["start"] = pygame.Rect(center_x - 120, height - 95, 240, 52)
        draw_button(screen, setup_rects["start"], "Start game", True)
        if "setup_error" in globals() and setup_error:
            draw_text(screen, setup_error, small_font, (235, 95, 95), (center_x, height - 125), "midbottom")

    elif page == "ai_settings":
        draw_text(screen, "AI Assistant Settings", title_font, TEXT, (width // 2, 55), "midtop")
        draw_text(screen, "Choose a provider and model. Ollama connects to a local model.", small_font, MUTED, (width // 2, 105), "midtop")

        center_x = width // 2
        ai_rects["back"] = pygame.Rect(24, 24, 120, 42)
        draw_button(screen, ai_rects["back"], "← Back", False, small_font)

        ai_rects["provider_prev"] = pygame.Rect(center_x - 205, 175, 50, 44)
        ai_rects["provider_next"] = pygame.Rect(center_x + 155, 175, 50, 44)
        draw_button(screen, ai_rects["provider_prev"], "◀")
        draw_button(screen, ai_rects["provider_next"], "▶")
        draw_text(screen, provider_name(ai_provider), header_font, TEXT, (center_x, 197), "center")

        draw_text(screen, "Model (you can type a custom model ID)", ui_font, TEXT, (center_x - 180, 250), "topleft")
        ai_rects["model_prev"] = pygame.Rect(center_x - 205, 280, 44, 44)
        ai_rects["model_next"] = pygame.Rect(center_x + 161, 280, 44, 44)
        ai_rects["model_input"] = pygame.Rect(center_x - 150, 280, 300, 44)
        draw_button(screen, ai_rects["model_prev"], "◀", False, small_font)
        draw_button(screen, ai_rects["model_next"], "▶", False, small_font)
        pygame.draw.rect(screen, (49, 53, 62), ai_rects["model_input"], border_radius=7)
        pygame.draw.rect(screen, BUTTON_ACTIVE if ai_model_focused else (82, 88, 100), ai_rects["model_input"], width=2, border_radius=7)
        draw_text(screen, ai_model, small_font, TEXT, (ai_rects["model_input"].left + 10, ai_rects["model_input"].centery), "midleft")

        if ai_provider == "ollama":
            draw_text(screen, "No API key needed. Start Ollama and install the model you entered.", small_font, MUTED, (center_x, 365), "midtop")
            draw_text(screen, "Local endpoint: 127.0.0.1:11434", small_font, MUTED, (center_x, 392), "midtop")
        else:
            draw_text(screen, "API key", ui_font, TEXT, (center_x - 180, 350), "topleft")
            ai_rects["key_input"] = pygame.Rect(center_x - 185, 380, 370, 44)
            pygame.draw.rect(screen, (49, 53, 62), ai_rects["key_input"], border_radius=7)
            pygame.draw.rect(screen, BUTTON_ACTIVE if ai_key_focused else (82, 88, 100), ai_rects["key_input"], width=2, border_radius=7)
            hidden_key = "•" * min(len(ai_key_input), 42)
            draw_text(screen, hidden_key or "Click here to enter your key", small_font, TEXT if hidden_key else MUTED, (ai_rects["key_input"].left + 12, ai_rects["key_input"].centery), "midleft")
            ai_rects["save_key"] = pygame.Rect(center_x - 100, 440, 200, 42)
            draw_button(screen, ai_rects["save_key"], "Save API key", True, small_font)
            draw_text(screen, f"Saved key: {ai_key_mask}", small_font, MUTED, (center_x, 495), "midtop")
        if ai_status:
            draw_wrapped_text(screen, ai_status, small_font, (235, 190, 105), pygame.Rect(center_x - 240, 525, 480, 42), max_lines=2)

        ai_rects["open_chat"] = pygame.Rect(center_x - 130, height - 105, 260, 48)
        draw_button(screen, ai_rects["open_chat"], "Open AI Assistant", False, ui_font)
        if ai_provider != "ollama":
            draw_text(screen, "Cloud API keys are stored in the OS credential manager.", small_font, MUTED, (center_x, height - 38), "midbottom")

    elif page == "ai_chat":
        ai_rects["back"] = pygame.Rect(24, 24, 120, 42)
        draw_button(screen, ai_rects["back"], "← Settings", False, small_font)
        draw_text(screen, provider_name(ai_provider), header_font, TEXT, (width // 2, 31), "midtop")

        transcript = pygame.Rect(36, 82, width - 72, height - 226)
        pygame.draw.rect(screen, PANEL, transcript, border_radius=10)
        recent_messages = ai_chat_messages[-5:]
        y = transcript.top + 12
        for role, message in recent_messages:
            if y >= transcript.bottom - 24:
                break
            label = "You" if role == "you" else provider_name(ai_provider)
            color = (130, 200, 245) if role == "you" else (145, 220, 165)
            draw_text(screen, label, small_font, color, (transcript.left + 14, y))
            content_rect = pygame.Rect(transcript.left + 14, y + 21, transcript.width - 28, 54)
            draw_wrapped_text(screen, message, small_font, TEXT, content_rect, max_lines=3)
            y += 78
        if not recent_messages:
            draw_wrapped_text(screen, "Ask a chess question, request an explanation, or review your current game with the coach controls below.", ui_font, MUTED, pygame.Rect(transcript.left + 20, transcript.top + 20, transcript.width - 40, 75), max_lines=3)
        if ai_request_pending:
            draw_text(screen, "Thinking...", small_font, MUTED, (transcript.left + 16, transcript.bottom - 25))

        coach_y = height - 128
        draw_text(screen, "Coach level:", small_font, MUTED, (36, coach_y + 19), "midleft")
        ai_rects["level_prev"] = pygame.Rect(132, coach_y, 38, 38)
        ai_rects["level_next"] = pygame.Rect(275, coach_y, 38, 38)
        draw_button(screen, ai_rects["level_prev"], "◀", False, small_font)
        draw_button(screen, ai_rects["level_next"], "▶", False, small_font)
        draw_text(screen, coach_level.title(), small_font, TEXT, (205, coach_y + 19), "center")
        ai_rects["coach"] = pygame.Rect(330, coach_y, 220, 38)
        draw_button(screen, ai_rects["coach"], "Review current game", bool(move_sans), small_font)
        if not move_sans:
            draw_text(screen, "Play some moves first", small_font, MUTED, (565, coach_y + 19), "midleft")

        ai_rects["chat_input"] = pygame.Rect(36, height - 76, width - 190, 46)
        pygame.draw.rect(screen, (49, 53, 62), ai_rects["chat_input"], border_radius=7)
        pygame.draw.rect(screen, BUTTON_ACTIVE if ai_chat_focused else (82, 88, 100), ai_rects["chat_input"], width=2, border_radius=7)
        draw_text(screen, ai_chat_input or "Type a message and press Enter...", small_font, TEXT if ai_chat_input else MUTED, (ai_rects["chat_input"].left + 12, ai_rects["chat_input"].centery), "midleft")
        ai_rects["send"] = pygame.Rect(width - 140, height - 76, 104, 46)
        draw_button(screen, ai_rects["send"], "Send", not ai_request_pending, small_font)

    else:
        # Resize SVG piece images when needed
        if sq_size != cached_piece_size:
            piece_px = max(1, int(sq_size * 0.82))
            try:
                scaled_pieces = {
                    symbol: pygame.image.load_sized_svg(
                        os.path.join(ASSET_DIR, filename), (piece_px, piece_px)
                    ).convert_alpha()
                    for symbol, filename in PIECE_FILES.items()
                }
                cached_piece_size = sq_size
            except (pygame.error, FileNotFoundError):
                scaled_pieces = {}

        shown_board = viewed_board()
        panel_rect = pygame.Rect(panel_x, 0, panel_w, height)
        pygame.draw.rect(screen, PANEL, panel_rect)
        pygame.draw.rect(screen, PANEL_TOP, (panel_x, 0, panel_w, 58))

        # Sidebar status and clocks
        if timeout_winner is not None:
            status = "White wins on time" if timeout_winner == chess.WHITE else "Black wins on time"
            status_color = (235, 95, 95)
        elif board.is_checkmate():
            status = "Checkmate: White wins" if board.turn == chess.BLACK else "Checkmate: Black wins"
            status_color = (21, 184, 209)
        elif board.is_check():
            status = "Check!"
            status_color = (235, 95, 95)
        else:
            status = "White to move" if board.turn == chess.WHITE else "Black to move"
            status_color = TEXT
        draw_text(screen, status, header_font, status_color, (panel_x + 16, 29), "midleft")

        if mode == "pvp":
            white_clock = max(0, int(remaining[chess.WHITE]))
            black_clock = max(0, int(remaining[chess.BLACK]))
            clock_y = 76
            for color, label, value in ((chess.WHITE, "White", white_clock), (chess.BLACK, "Black", black_clock)):
                mins, secs = divmod(value, 60)
                active = board.turn == color and timeout_winner is None and not board.is_game_over()
                clock_rect = pygame.Rect(panel_x + 14, clock_y, max(80, panel_w - 28), 42)
                pygame.draw.rect(screen, (65, 70, 82) if active else (42, 45, 52), clock_rect, border_radius=7)
                draw_text(screen, label, small_font, MUTED, (clock_rect.left + 10, clock_rect.centery), "midleft")
                draw_text(screen, f"{mins:02}:{secs:02}", ui_font, TEXT, (clock_rect.right - 10, clock_rect.centery), "midright")
                clock_y += 50
            list_top = clock_y + 8
        elif mode == "bot":
            side_label = "White" if human_color == chess.WHITE else "Black"
            draw_text(screen, f"Stockfish · Elo {bot_elo} · You play {side_label}", small_font, MUTED, (panel_x + 16, 74), "topleft")
            list_top = 108
        else:
            side_label = "White" if human_color == chess.WHITE else "Black"
            draw_text(screen, f"{provider_name(ai_provider)} · {ai_model} · You play {side_label}", small_font, MUTED, (panel_x + 16, 74), "topleft")
            if llm_status:
                draw_wrapped_text(screen, llm_status, small_font, MUTED, pygame.Rect(panel_x + 16, 96, max(60, panel_w - 32), 38), max_lines=2)
            if board.turn != human_color and not ai_request_pending and not board.is_game_over():
                game_rects["retry_llm"] = pygame.Rect(panel_x + 12, 132, min(130, max(80, panel_w - 24)), 32)
                draw_button(screen, game_rects["retry_llm"], "Retry LLM", False, small_font)
            list_top = 172

        # History list. Clicking a row shows the position after that ply.
        footer_h = 66
        list_bottom = height - footer_h - 58
        row_h = 30
        total_rows = (len(move_sans) + 1) // 2
        max_rows = max(1, (list_bottom - list_top) // row_h)
        start_row = max(0, total_rows - max_rows)
        for index, san in enumerate(move_sans):
            row_number = index // 2
            if row_number < start_row:
                continue
            y = list_top + (row_number - start_row) * row_h
            row_rect = pygame.Rect(panel_x + 8, y, max(1, panel_w - 16), row_h)
            if index + 1 == view_ply:
                pygame.draw.rect(screen, (65, 70, 82), row_rect, border_radius=5)
            history_rects.append((row_rect, index + 1))
            if index % 2 == 0:
                draw_text(screen, f"{row_number + 1}.", small_font, MUTED, (panel_x + 16, y + row_h // 2), "midleft")
            move_x = panel_x + 58 if index % 2 == 0 else panel_x + max(130, panel_w // 2)
            label = move_feedback[index] if index < len(move_feedback) else "Analyzing..."
            label_color = {
                "Best": (85, 210, 140),
                "Excellent": (105, 200, 145),
                "Good": (135, 195, 135),
                "Inaccuracy": (230, 190, 90),
                "Mistake": (235, 145, 90),
                "Blunder": (235, 95, 95),
                "Analyzing...": MUTED,
                "Unavailable": MUTED,
            }.get(label, MUTED)
            move_line = f"{san} · {label}"
            draw_text(screen, move_line, small_font, label_color, (move_x, y + row_h // 2), "midleft")

        # Navigation controls and return-to-live button
        nav_y = height - 52
        nav_w = max(40, (panel_w - 56) // 3)
        game_rects["back"] = pygame.Rect(panel_x + 10, nav_y, nav_w, 38)
        game_rects["forward"] = pygame.Rect(panel_x + 18 + nav_w, nav_y, nav_w, 38)
        game_rects["live"] = pygame.Rect(panel_x + 26 + nav_w * 2, nav_y, nav_w, 38)
        draw_button(screen, game_rects["back"], "◀ Back", view_ply > 0, small_font)
        draw_button(screen, game_rects["forward"], "Forward ▶", view_ply < len(game_moves), small_font)
        draw_button(screen, game_rects["live"], "Live", view_ply == len(game_moves), small_font)

        game_rects["new"] = pygame.Rect(panel_x + 12, height - 100, max(1, panel_w - 98), 36)
        game_rects["ai"] = pygame.Rect(panel_x + max(12, panel_w - 78), height - 100, max(1, min(66, panel_w - 12)), 36)
        draw_button(screen, game_rects["new"], "Setup / New Game", False, small_font)
        draw_button(screen, game_rects["ai"], "AI", True, small_font)
        if view_ply != len(game_moves):
            draw_text(screen, "Reviewing history · moves are paused", small_font, MUTED, (panel_x + 14, height - 112), "bottomleft")

        # Board squares and pieces
        last_move = game_moves[view_ply - 1] if view_ply > 0 else None
        for row in range(8):
            for col in range(8):
                is_light = (row + col) % 2 == 0
                sq = chess.square(col, 7 - row)
                if last_move and sq in (last_move.from_square, last_move.to_square):
                    square_color = LAST_LIGHT if is_light else LAST_DARK
                else:
                    square_color = LIGHT if is_light else DARK
                rect = pygame.Rect(board_x + col * sq_size, board_y + row * sq_size, sq_size, sq_size)
                pygame.draw.rect(screen, square_color, rect)

                if col == 0:
                    coord_color = DARK if is_light else LIGHT
                    draw_text(screen, 8 - row, coord_font, coord_color, (rect.left + 4, rect.top + 3))
                if row == 7:
                    coord_color = DARK if is_light else LIGHT
                    file_surf = coord_font.render(chess.FILE_NAMES[col], True, coord_color)
                    screen.blit(file_surf, file_surf.get_rect(bottomright=(rect.right - 4, rect.bottom - 2)))

                if view_ply == len(game_moves) and sq == selected_sq:
                    pygame.draw.rect(screen, (246, 246, 105), rect, 4)
                if view_ply == len(game_moves) and selected_sq is not None:
                    for legal_move in board.legal_moves:
                        if legal_move.from_square == selected_sq and legal_move.to_square == sq:
                            pygame.draw.circle(screen, (70, 120, 85), rect.center, max(3, sq_size // 10))
                if flash_sq == sq and now < flash_until:
                    pygame.draw.rect(screen, (220, 60, 60), rect, 4)
                if shown_board.is_check() and sq == shown_board.king(shown_board.turn):
                    pygame.draw.rect(screen, (220, 60, 60), rect, 4)

                piece = shown_board.piece_at(sq)
                if piece is not None:
                    if scaled_pieces:
                        piece_surface = scaled_pieces[piece.symbol()]
                    else:
                        piece_surface = piece_font.render(piece.unicode_symbol(), True, (20, 20, 20))
                    screen.blit(piece_surface, piece_surface.get_rect(center=rect.center))

    # Small result and analysis dialog after checkmate or flag fall.
    result_button_rect = pygame.Rect(0, 0, 0, 0)
    if page == "game" and (board.is_checkmate() or timeout_winner is not None):
        shade = pygame.Surface((width, height), pygame.SRCALPHA)
        shade.fill((0, 0, 0, 145))
        screen.blit(shade, (0, 0))

        modal_w = min(460, max(320, width - 40))
        modal_h = 270
        modal = pygame.Rect(0, 0, modal_w, modal_h)
        modal.center = (width // 2, height // 2)
        pygame.draw.rect(screen, (38, 41, 49), modal, border_radius=16)
        pygame.draw.rect(screen, (86, 94, 108), modal, width=2, border_radius=16)

        if timeout_winner is not None:
            winner_label = "White wins on time" if timeout_winner == chess.WHITE else "Black wins on time"
            result_title = "Time expired"
        else:
            winner = not board.turn
            winner_label = "White wins" if winner == chess.WHITE else "Black wins"
            result_title = "Checkmate"

        draw_text(screen, result_title, title_font, TEXT, (modal.centerx, modal.top + 34), "center")
        draw_text(screen, winner_label, ui_font, (21, 184, 209), (modal.centerx, modal.top + 78), "center")

        good_count = sum(label in {"Best", "Excellent", "Good"} for label in move_feedback)
        inaccurate_count = sum(label == "Inaccuracy" for label in move_feedback)
        bad_count = sum(label in {"Mistake", "Blunder"} for label in move_feedback)
        pending_count = sum(label == "Analyzing..." for label in move_feedback)
        unavailable_count = sum(label == "Unavailable" for label in move_feedback)
        draw_text(screen, f"Good moves: {good_count}", ui_font, (110, 205, 140), (modal.left + 44, modal.top + 122))
        draw_text(screen, f"Inaccuracies: {inaccurate_count}", ui_font, (230, 190, 90), (modal.left + 44, modal.top + 154))
        draw_text(screen, f"Mistakes / blunders: {bad_count}", ui_font, (235, 105, 105), (modal.left + 44, modal.top + 186))
        if pending_count:
            draw_text(screen, f"Analyzing {pending_count} move(s)...", small_font, MUTED, (modal.centerx, modal.top + 218), "center")
        elif unavailable_count:
            draw_text(screen, "Some moves could not be analyzed", small_font, MUTED, (modal.centerx, modal.top + 218), "center")

        result_button_rect = pygame.Rect(modal.centerx - 100, modal.bottom - 54, 200, 38)
        draw_button(screen, result_button_rect, "Close", False, ui_font)

    pygame.display.flip()
    clock.tick(60)

analysis_queue.put(None)
if analysis_thread is not None:
    analysis_thread.join(timeout=1.0)
close_engine()
pygame.quit()
sys.exit()
