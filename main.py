import pygame
import chess
import chess.engine

pygame.init()
screen = pygame.display.set_mode((924, 640), pygame.RESIZABLE)
pygame.display.set_caption("ChessField")
clock = pygame.time.Clock()

engine =  chess.engine.SimpleEngine.popen_uci("engine/stockfish.exe")
engine.configure({"UCI_LimitStrength": True, "UCI_Elo": 1350})

window = pygame.Window.from_display_module()
window.minimum_size = (924, 640)
window.maximize()

bot_thinking = False
bot_move_at = 0
running = True

# Colors
light = (238, 214, 177)
dark = (184, 139, 94)
last_move_light = (246, 246, 130)
last_move_dark = (186, 202, 68)

# Selection and error-highlight state
selected_sq = None
flash_sq = None
flash_until = 0

# Layout variables
menu_w = 170
pad = 24
board_x = menu_w + pad
board_y = pad
sq_size = 64

exit_rect = pygame.Rect(0, 0, 0, 0)
undo_rect = pygame.Rect(0, 0, 0, 0)
reset_rect = pygame.Rect(0, 0, 0, 0)

# Fonts
coord_font = pygame.font.SysFont("arial", 15, bold=True)
title_font = pygame.font.SysFont("arial", 26, bold=True)
header_font = pygame.font.SysFont("arial", 21, bold=True)
font = pygame.font.SysFont("arial", 36, bold=True)
ui_font = pygame.font.SysFont("arial", 20, bold=True)
btn_font = pygame.font.SysFont("arial", 18, bold=True)

# Piece SVG mapping
PIECE_FILES = {
    "P": "wP.svg", "N": "wN.svg", "B": "wB.svg",
    "R": "wR.svg", "Q": "wQ.svg", "K": "wK.svg",
    "p": "bP.svg", "n": "bN.svg", "b": "bB.svg",
    "r": "bR.svg", "q": "bQ.svg", "k": "bK.svg",
}

scaled_pieces = {}
cached_sq_size = 0

board = chess.Board()
move_history = []

while running:
    # Handle input events
    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            running = False

        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            # Left menu: Exit button
            if exit_rect.collidepoint(event.pos):
                running = False
                continue

            # Right panel: Undo move button
            if undo_rect.collidepoint(event.pos):
                if board.move_stack:
                    board.pop()
                    move_history.pop()
                    selected_sq = None
                continue

            # Right panel: New game button
            if reset_rect.collidepoint(event.pos):
                board.reset()
                move_history.clear()
                selected_sq = None
                flash_sq = None
                continue

            x, y = event.pos
            col = (x - board_x) // sq_size
            row = (y - board_y) // sq_size

            if not (0 <= col < 8 and 0 <= row < 8):
                continue

            # Convert screen coordinates to a python-chess square index
            sq = chess.square(col, 7 - row)

            if selected_sq is None:
                # First click: select a piece belonging to the side to move
                piece = board.piece_at(sq)
                if piece is not None and piece.color == board.turn:
                    selected_sq = sq
            else:
                # Second click: attempt the move
                target_piece = board.piece_at(sq)

                if target_piece is not None and target_piece.color == board.turn:
                    selected_sq = sq
                else:
                    piece = board.piece_at(selected_sq)

                    if piece is None:
                        selected_sq = None
                        continue

                    check = piece.piece_type
                    move = chess.Move(selected_sq, sq)

                    if check == chess.PAWN:
                        if (
                            piece.color == chess.WHITE
                            and chess.square_rank(sq) == 7
                        ):
                            move = chess.Move(
                                selected_sq, sq, promotion=chess.QUEEN
                            )
                        elif (
                            piece.color == chess.BLACK
                            and chess.square_rank(sq) == 0
                        ):
                            move = chess.Move(
                                selected_sq, sq, promotion=chess.QUEEN
                            )

                    if move in board.legal_moves:
                        san = board.san(move)
                        move_history.append(san)
                        board.push(move)
                        selected_sq = None
                        bot_thinking = True
                        bot_move_at = pygame.time.get_ticks() + 1500
                    else:
                        # Illegal move: trigger a 300 ms flash and clear selection
                        flash_sq = sq
                        flash_until = pygame.time.get_ticks() + 300
                        selected_sq = None

    w, h = screen.get_size()
    screen.fill((35, 38, 45))

    # Calculate board dimensions and position
    board_area_width = int((w - menu_w) * 0.65)
    sq_size = min(board_area_width, h - pad * 2) // 8
    board_px = sq_size * 8
    board_x = menu_w + pad
    board_y = (h - board_px) // 2

    # Render SVGs only when square size changes
    if sq_size != cached_sq_size:
        piece_px = int(sq_size * 0.82)
        scaled_pieces = {
            symbol: pygame.image.load_sized_svg(
                f"assets/{filename}", (piece_px, piece_px)
            ).convert_alpha()
            for symbol, filename in PIECE_FILES.items()
        }
        cached_sq_size = sq_size

    # Left menu
    menu_rect = pygame.Rect(0, 0, menu_w, h)
    pygame.draw.rect(screen, (26, 28, 33), menu_rect)

    title_surf = title_font.render("ChessField", True, (250, 250, 250))
    screen.blit(title_surf, (20, 22))

    exit_rect = pygame.Rect(16, h - 56, menu_w - 32, 40)
    pygame.draw.rect(screen, (45, 48, 56), exit_rect, border_radius=8)
    exit_surf = btn_font.render("Quit", True, (230, 230, 230))
    screen.blit(exit_surf, exit_surf.get_rect(center=exit_rect.center))

    # Right panel
    panel_x = board_x + board_px + pad
    panel_w = w - panel_x
    panel_rect = pygame.Rect(panel_x, 0, panel_w, h)
    pygame.draw.rect(screen, (32, 34, 40), panel_rect)

    # Header with turn and game status
    header_h = 56
    header_rect = pygame.Rect(panel_x, 0, panel_w, header_h)
    pygame.draw.rect(screen, (26, 28, 33), header_rect)

    if board.is_checkmate():
        status_text = (
            "Checkmate! White wins."
            if board.turn == chess.BLACK
            else "Checkmate! Black wins."
        )
        status_color = (21, 184, 209)
    elif board.is_stalemate() or board.is_insufficient_material():
        status_text = "Ничья"
        status_color = (200, 200, 200)
    elif board.is_check():
        status_text = (
            "Check! White to move"
            if board.turn == chess.WHITE
            else "Check! Black to move"
        )
        status_color = (235, 95, 95)
    else:
        status_text = (
            "White to move"
            if board.turn == chess.WHITE
            else "Black to move"
        )
        status_color = (240, 240, 240)

    status_surf = header_font.render(status_text, True, status_color)
    screen.blit(
        status_surf,
        status_surf.get_rect(midleft=(panel_x + 20, header_h // 2)),
    )

    # Move history list
    footer_h = 68
    list_top = header_h + 8
    list_bottom = h - footer_h - 8
    row_h = 34
    max_visible_rows = max(1, (list_bottom - list_top) // row_h)

    total_rows = (len(move_history) + 1) // 2
    start_row = max(0, total_rows - max_visible_rows)

    # Draw alternating row backgrounds
    for visible_i in range(min(total_rows, max_visible_rows)):
        actual_row = start_row + visible_i
        row_y = list_top + visible_i * row_h
        row_bg = (38, 41, 48) if actual_row % 2 == 0 else (32, 34, 40)
        pygame.draw.rect(screen, row_bg, (panel_x, row_y, panel_w, row_h))

    # Draw move numbers and move texts
    col_white_x = panel_x + 62
    col_black_x = panel_x + 62 + max(75, (panel_w - 75) // 2)

    for index, move_text in enumerate(move_history):
        row_num = index // 2
        if row_num < start_row:
            continue

        visible_i = row_num - start_row
        row_y = list_top + visible_i * row_h
        center_y = row_y + row_h // 2

        if index % 2 == 0:
            num_surf = ui_font.render(
                f"{row_num + 1}.", True, (130, 135, 145)
            )
            screen.blit(
                num_surf,
                num_surf.get_rect(midleft=(panel_x + 18, center_y)),
            )

        move_x = col_white_x if index % 2 == 0 else col_black_x
        move_surf = ui_font.render(move_text, True, (240, 242, 245))
        move_rect = move_surf.get_rect(midleft=(move_x, center_y))

        if index == len(move_history) - 1:
            pill_rect = move_rect.inflate(14, 6)
            pygame.draw.rect(
                screen, (65, 70, 82), pill_rect, border_radius=6
            )

        screen.blit(move_surf, move_rect)

    # Bottom controls
    footer_rect = pygame.Rect(panel_x, h - footer_h, panel_w, footer_h)
    pygame.draw.rect(screen, (26, 28, 33), footer_rect)

    btn_gap = 12
    btn_w = (panel_w - 32 - btn_gap) // 2
    btn_h = 40
    btn_y = h - footer_h + (footer_h - btn_h) // 2

    undo_rect = pygame.Rect(panel_x + 16, btn_y, btn_w, btn_h)
    reset_rect = pygame.Rect(
        panel_x + 16 + btn_w + btn_gap, btn_y, btn_w, btn_h
    )

    pygame.draw.rect(screen, (45, 48, 56), undo_rect, border_radius=8)
    undo_surf = btn_font.render("Undo", True, (230, 230, 230))
    screen.blit(undo_surf, undo_surf.get_rect(center=undo_rect.center))

    pygame.draw.rect(screen, (58, 115, 75), reset_rect, border_radius=8)
    reset_surf = btn_font.render("New Game", True, (245, 245, 245))
    screen.blit(reset_surf, reset_surf.get_rect(center=reset_rect.center))

    # Board rendering
    last_move = board.peek() if board.move_stack else None

    for row in range(8):
        for col in range(8):
            is_light = (row + col) % 2 == 0
            sq = chess.square(col, 7 - row)

            # Highlight squares of the last move
            if last_move and (
                sq == last_move.from_square or sq == last_move.to_square
            ):
                color = last_move_light if is_light else last_move_dark
            else:
                color = light if is_light else dark

            rect = pygame.Rect(
                board_x + col * sq_size,
                board_y + row * sq_size,
                sq_size,
                sq_size,
            )
            pygame.draw.rect(screen, color, rect)

            # Rank numbers (8..1) on the left edge
            if col == 0:
                text_color = dark if is_light else light
                num_surf = coord_font.render(str(8 - row), True, text_color)
                screen.blit(num_surf, (rect.left + 4, rect.top + 3))

            # File letters (a..h) on the bottom edge
            if row == 7:
                text_color = dark if is_light else light
                file_surf = coord_font.render(
                    chess.FILE_NAMES[col], True, text_color
                )
                file_rect = file_surf.get_rect(
                    bottomright=(rect.right - 4, rect.bottom - 2)
                )
                screen.blit(file_surf, file_rect)

            # Selected square
            if sq == selected_sq:
                pygame.draw.rect(screen, (246, 246, 105), rect, 4)

            # Legal move hints
            if selected_sq is not None:
                for move in board.legal_moves:
                    if (
                        move.from_square == selected_sq
                        and move.to_square == sq
                    ):
                        pygame.draw.circle(
                            screen,
                            (70, 120, 85),
                            rect.center,
                            sq_size // 10,
                        )

            # Illegal move flash
            if (
                flash_sq is not None
                and pygame.time.get_ticks() < flash_until
                and flash_sq == sq
            ):
                pygame.draw.rect(screen, (220, 60, 60), rect, 4)

            # King in check
            if board.is_check() and sq == board.king(board.turn):
                pygame.draw.rect(screen, (220, 60, 60), rect, 4)

            # Draw piece SVG
            piece = board.piece_at(sq)
            if piece is not None:
                surf = scaled_pieces[piece.symbol()]
                screen.blit(surf, surf.get_rect(center=rect.center))

    # Checkmate banner over board center
    if board.is_checkmate():
        winner = not board.turn
        msg = (
            "Checkmate! White Won!!"
            if winner == chess.WHITE
            else "Checkmate! Black Won!!"
        )
        text = font.render(msg, True, (21, 184, 209))
        board_center = (board_x + board_px // 2, board_y + board_px // 2)
        screen.blit(text, text.get_rect(center=board_center))

    # Reset illegal move timer
    if flash_sq is not None and pygame.time.get_ticks() >= flash_until:
        flash_sq = None
        flash_until = 0

    pygame.display.flip()

    if bot_thinking and pygame.time.get_ticks() >= bot_move_at:
        if board.turn == chess.BLACK and not board.is_game_over():
            result = engine.play(board, chess.engine.Limit(time=0.05, depth=6))
            san = board.san(result.move)
            move_history.append(san)
            board.push(result.move)
        bot_thinking = False

    
    clock.tick(60)
    pygame.display.flip()

engine.quit()
pygame.quit()