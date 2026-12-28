import os
import sys
import pygame
import chess
import chess.engine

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
mode = "pvp"                  # pvp or bot
bot_elo = 1350
human_color = chess.WHITE
bot_delay_seconds = 1.0
bot_move_at = 0
timer_minutes = 5
increment_seconds = 0
clock_presets = [(3, 2), (5, 0), (10, 0), (15, 10)]
preset_index = 1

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
history_rects = []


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
    global page, selected_sq, bot_pending, bot_move_at

    close_engine()
    board = chess.Board()
    game_moves = []
    move_sans = []
    view_ply = 0
    timeout_winner = None
    selected_sq = None
    bot_pending = False

    if mode == "pvp":
        remaining = [float(timer_minutes * 60), float(timer_minutes * 60)]
        clock_increment = increment_seconds
    else:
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
            setup_error = f"Stockfish не запустился: {error}"
            page = "setup"
            return setup_error

    last_clock_tick = pygame.time.get_ticks()
    bot_pending = mode == "bot" and board.turn != human_color
    bot_move_at = last_clock_tick + int(bot_delay_seconds * 1000)
    page = "game"
    return None


def viewed_board():
    shown = chess.Board()
    for move in game_moves[:view_ply]:
        shown.push(move)
    return shown


def add_move(move):
    global view_ply
    san = board.san(move)
    game_moves.append(move)
    move_sans.append(san)
    board.push(move)
    view_ply = len(game_moves)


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

        if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
            continue

        pos = event.pos
        if page == "setup":
            if setup_rects.get("pvp", pygame.Rect(0, 0, 0, 0)).collidepoint(pos):
                mode = "pvp"
            elif setup_rects.get("bot", pygame.Rect(0, 0, 0, 0)).collidepoint(pos):
                mode = "bot"
            elif mode == "bot" and setup_rects.get("elo_down", pygame.Rect(0, 0, 0, 0)).collidepoint(pos):
                bot_elo = max(800, bot_elo - 100)
            elif mode == "bot" and setup_rects.get("elo_up", pygame.Rect(0, 0, 0, 0)).collidepoint(pos):
                bot_elo = min(2400, bot_elo + 100)
            elif mode == "bot" and setup_rects.get("side_white", pygame.Rect(0, 0, 0, 0)).collidepoint(pos):
                human_color = chess.WHITE
            elif mode == "bot" and setup_rects.get("side_black", pygame.Rect(0, 0, 0, 0)).collidepoint(pos):
                human_color = chess.BLACK
            elif mode == "bot" and setup_rects.get("delay_down", pygame.Rect(0, 0, 0, 0)).collidepoint(pos):
                bot_delay_seconds = max(0.0, round(bot_delay_seconds - 0.5, 1))
            elif mode == "bot" and setup_rects.get("delay_up", pygame.Rect(0, 0, 0, 0)).collidepoint(pos):
                bot_delay_seconds = min(10.0, round(bot_delay_seconds + 0.5, 1))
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
        if mode == "bot" and board.turn != human_color:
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
                    if mode == "bot":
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

    width, height = screen.get_size()
    menu_w, pad, board_x, board_y, sq_size, board_px, panel_x, panel_w = get_layout(width, height)
    screen.fill(BG)
    setup_rects = {}
    game_rects = {}
    history_rects = []

    if page == "setup":
        draw_text(screen, "ChessField", title_font, TEXT, (width // 2, 70), "midtop")
        draw_text(screen, "Настройки партии", header_font, MUTED, (width // 2, 120), "midtop")

        center_x = width // 2
        setup_rects["pvp"] = pygame.Rect(center_x - 230, 175, 210, 48)
        setup_rects["bot"] = pygame.Rect(center_x + 20, 175, 210, 48)
        draw_button(screen, setup_rects["pvp"], "Игрок vs Игрок", mode == "pvp")
        draw_button(screen, setup_rects["bot"], "Игрок vs Бот", mode == "bot")

        if mode == "bot":
            draw_text(screen, "Сила Stockfish (Elo)", ui_font, TEXT, (center_x, 245), "midtop")
            setup_rects["elo_down"] = pygame.Rect(center_x - 140, 282, 50, 42)
            setup_rects["elo_up"] = pygame.Rect(center_x + 90, 282, 50, 42)
            draw_button(screen, setup_rects["elo_down"], "−")
            draw_button(screen, setup_rects["elo_up"], "+")
            draw_text(screen, bot_elo, title_font, TEXT, (center_x, 303), "center")

            draw_text(screen, "За какую сторону играешь?", ui_font, TEXT, (center_x, 350), "midtop")
            setup_rects["side_white"] = pygame.Rect(center_x - 180, 388, 160, 42)
            setup_rects["side_black"] = pygame.Rect(center_x + 20, 388, 160, 42)
            draw_button(screen, setup_rects["side_white"], "Белыми", human_color == chess.WHITE)
            draw_button(screen, setup_rects["side_black"], "Чёрными", human_color == chess.BLACK)

            draw_text(screen, "Пауза перед ответом бота", ui_font, TEXT, (center_x, 452), "midtop")
            setup_rects["delay_down"] = pygame.Rect(center_x - 130, 488, 46, 40)
            setup_rects["delay_up"] = pygame.Rect(center_x + 84, 488, 46, 40)
            draw_button(screen, setup_rects["delay_down"], "−")
            draw_button(screen, setup_rects["delay_up"], "+")
            draw_text(screen, f"{bot_delay_seconds:.1f} сек", ui_font, TEXT, (center_x, 508), "center")
            draw_text(screen, "Stockfish должен находиться в папке engine.", small_font, MUTED, (center_x, 545), "midtop")
        else:
            draw_text(screen, "Контроль времени (только для Игрок vs Игрок)", ui_font, TEXT, (center_x, 250), "midtop")
            setup_rects["preset_prev"] = pygame.Rect(center_x - 175, 288, 48, 42)
            setup_rects["preset_next"] = pygame.Rect(center_x + 127, 288, 48, 42)
            draw_button(screen, setup_rects["preset_prev"], "◀")
            draw_button(screen, setup_rects["preset_next"], "▶")
            draw_text(screen, f"{timer_minutes} мин + {increment_seconds} сек", title_font, TEXT, (center_x, 309), "center")
            draw_text(screen, "Можно выбрать пресет стрелками или изменить значения ниже.", small_font, MUTED, (center_x, 342), "midtop")

            draw_text(screen, "Минуты", small_font, TEXT, (center_x - 112, 405), "midtop")
            draw_text(screen, "Добавка за ход, секунды", small_font, TEXT, (center_x + 125, 405), "midtop")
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
        draw_button(screen, setup_rects["start"], "Начать партию", True)
        if "setup_error" in globals() and setup_error:
            draw_text(screen, setup_error, small_font, (235, 95, 95), (center_x, height - 125), "midbottom")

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
            status = "Флаг упал: победа белых" if timeout_winner == chess.WHITE else "Флаг упал: победа чёрных"
            status_color = (235, 95, 95)
        elif board.is_checkmate():
            status = "Мат: победа белых" if board.turn == chess.BLACK else "Мат: победа чёрных"
            status_color = (21, 184, 209)
        elif board.is_check():
            status = "Шах!"
            status_color = (235, 95, 95)
        else:
            status = "Ход белых" if board.turn == chess.WHITE else "Ход чёрных"
            status_color = TEXT
        draw_text(screen, status, header_font, status_color, (panel_x + 16, 29), "midleft")

        if mode == "pvp":
            white_clock = max(0, int(remaining[chess.WHITE]))
            black_clock = max(0, int(remaining[chess.BLACK]))
            clock_y = 76
            for color, label, value in ((chess.WHITE, "Белые", white_clock), (chess.BLACK, "Чёрные", black_clock)):
                mins, secs = divmod(value, 60)
                active = board.turn == color and timeout_winner is None and not board.is_game_over()
                clock_rect = pygame.Rect(panel_x + 14, clock_y, max(80, panel_w - 28), 42)
                pygame.draw.rect(screen, (65, 70, 82) if active else (42, 45, 52), clock_rect, border_radius=7)
                draw_text(screen, label, small_font, MUTED, (clock_rect.left + 10, clock_rect.centery), "midleft")
                draw_text(screen, f"{mins:02}:{secs:02}", ui_font, TEXT, (clock_rect.right - 10, clock_rect.centery), "midright")
                clock_y += 50
            list_top = clock_y + 8
        else:
            side_label = "белыми" if human_color == chess.WHITE else "чёрными"
            draw_text(screen, f"Stockfish · Elo {bot_elo} · ты играешь {side_label}", small_font, MUTED, (panel_x + 16, 74), "topleft")
            list_top = 108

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
            draw_text(screen, san, ui_font, TEXT, (move_x, y + row_h // 2), "midleft")

        # Navigation controls and return-to-live button
        nav_y = height - 52
        nav_w = max(40, (panel_w - 56) // 3)
        game_rects["back"] = pygame.Rect(panel_x + 10, nav_y, nav_w, 38)
        game_rects["forward"] = pygame.Rect(panel_x + 18 + nav_w, nav_y, nav_w, 38)
        game_rects["live"] = pygame.Rect(panel_x + 26 + nav_w * 2, nav_y, nav_w, 38)
        draw_button(screen, game_rects["back"], "◀ Назад", view_ply > 0, small_font)
        draw_button(screen, game_rects["forward"], "Вперёд ▶", view_ply < len(game_moves), small_font)
        draw_button(screen, game_rects["live"], "Текущая", view_ply == len(game_moves), small_font)

        game_rects["new"] = pygame.Rect(panel_x + 12, height - 100, max(1, panel_w - 24), 36)
        draw_button(screen, game_rects["new"], "Настройки / новая партия", False, small_font)
        if view_ply != len(game_moves):
            draw_text(screen, "Просмотр истории · ходы временно отключены", small_font, MUTED, (panel_x + 14, height - 112), "bottomleft")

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

    pygame.display.flip()
    clock.tick(60)

close_engine()
pygame.quit()
sys.exit()
