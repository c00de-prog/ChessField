import pygame
import chess

pygame.init()
screen = pygame.display.set_mode((924, 640), pygame.RESIZABLE)
pygame.display.set_caption("ChessField")
clock = pygame.time.Clock()

window = pygame.Window.from_display_module()
window.minimum_size = (924, 640)
window.maximize()

running = True

# Colors
light = (238, 214, 177)
dark = (184, 139, 94)

# Selection and error-highlight state
selected_sq = None   # Index of the selected piece (0..63), or None
flash_sq = None      # Square where the illegal move attempt happened
flash_until = 0      # Timestamp (ms) until the red highlight stays visible

# Layout variables
menu_w = 170
pad = 24
board_x = menu_w + pad
board_y = pad
sq_size = 64
exit_rect = pygame.Rect(0, 0, 0, 0)

# Fonts
coord_font = pygame.font.SysFont("arial", 15, bold=True)
title_font = pygame.font.SysFont("arial", 26, bold=True)
font = pygame.font.SysFont("arial", 36, bold=True)
ui_font = pygame.font.SysFont("arial", 22, bold=True)

# Load piece images from assets folder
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
            # Check click on "Выход" button
            if exit_rect.collidepoint(event.pos):
                running = False
                continue

            x, y = event.pos
            col = (x - board_x) // sq_size
            row = (y - board_y) // sq_size

            if not (0 <= col < 8 and 0 <= row < 8):
                continue

            # Convert screen coordinates to a python-chess square index (rank 0 at bottom)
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
                    check = piece.piece_type
                    move = chess.Move(selected_sq, sq)
                    if check == chess.PAWN:
                        if piece.color == chess.WHITE and chess.square_rank(sq) == 7:
                            move = chess.Move(selected_sq, sq, promotion=chess.QUEEN)
                        elif piece.color == chess.BLACK and chess.square_rank(sq) == 0:
                            move = chess.Move(selected_sq, sq, promotion=chess.QUEEN)

                    if move in board.legal_moves:
                        san = board.san(move)
                        move_history.append(san)
                        board.push(move)
                        selected_sq = None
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

    # Rescale piece images only when square size changes
    if sq_size != cached_sq_size:
        piece_px = int(sq_size * 0.82)
        scaled_pieces = {
            symbol: pygame.image.load_sized_svg(f"assets/{filename}", (piece_px, piece_px)).convert_alpha()
            for symbol, filename in PIECE_FILES.items()
        }
        cached_sq_size = sq_size


    # Draw left menu
    menu_rect = pygame.Rect(0, 0, menu_w, h)
    pygame.draw.rect(screen, (26, 28, 33), menu_rect)

    title_surf = title_font.render("ChessField", True, (250, 250, 250))
    screen.blit(title_surf, (20, 22))

    # Draw "Выход" button at the bottom of the left menu
    exit_rect = pygame.Rect(16, h - 56, menu_w - 32, 40)
    pygame.draw.rect(screen, (45, 48, 56), exit_rect, border_radius=8)
    exit_surf = ui_font.render("Выход", True, (230, 230, 230))
    screen.blit(exit_surf, exit_surf.get_rect(center=exit_rect.center))

    # Draw right panel
    panel_x = board_x + board_px + pad
    panel_rect = pygame.Rect(panel_x, 0, w - panel_x, h)
    pygame.draw.rect(screen, (43, 46, 54), panel_rect)

    # Draw board squares, coordinates, highlights, and pieces
    for row in range(8):
        for col in range(8):
            color = light if (row + col) % 2 == 0 else dark
            rect = pygame.Rect(board_x + col * sq_size, board_y + row * sq_size, sq_size, sq_size)
            pygame.draw.rect(screen, color, rect)

            # Rank numbers (8..1) on the left edge
            if col == 0:
                text_color = dark if color == light else light
                num_surf = coord_font.render(str(8 - row), True, text_color)
                screen.blit(num_surf, (rect.left + 4, rect.top + 3))

            # File letters (a..h) on the bottom edge
            if row == 7:
                text_color = dark if color == light else light
                file_surf = coord_font.render(chess.FILE_NAMES[col], True, text_color)
                file_rect = file_surf.get_rect(bottomright=(rect.right - 4, rect.bottom - 2))
                screen.blit(file_surf, file_rect)

            check = board.is_check()
            sq = chess.square(col, 7 - row)
            piece = board.piece_at(sq)

            # Yellow border for the selected piece
            if sq == selected_sq:
                pygame.draw.rect(screen, (246, 246, 105), rect, 4)

            # Green dots for legal destination squares
            if selected_sq is not None:
                for move in board.legal_moves:
                    if move.from_square == selected_sq:
                        if move.to_square == sq:
                            pygame.draw.circle(screen, (70, 120, 85), rect.center, sq_size // 10)

            # Red border on illegal move while the timer is still active
            if flash_sq is not None and pygame.time.get_ticks() < flash_until:
                if flash_sq == sq:
                    pygame.draw.rect(screen, (220, 60, 60), rect, 4)

            # Red border on king in check
            if check:
                if sq == board.king(board.turn):
                    pygame.draw.rect(screen, (220, 60, 60), rect, 4)

            # Draw the piece image over the square and borders
            if piece is not None:
                surf = scaled_pieces[piece.symbol()]
                screen.blit(surf, surf.get_rect(center=rect.center))

    # Draw checkmate text over the center of the board
    if board.is_checkmate():
        winner = not board.turn
        msg = "Checkmate! White Won!!" if winner == chess.WHITE else "Checkmate! Black Won!!"
        text = font.render(msg, True, (21, 184, 209))
        board_center = (board_x + board_px // 2, board_y + board_px // 2)
        screen.blit(text, text.get_rect(center=board_center))

    # Reset the error timer outside the board loops so frame state stays consistent
    if flash_sq is not None and pygame.time.get_ticks() >= flash_until:
        flash_sq = None
        flash_until = 0

    # Draw move history on the right panel
    for index, move_text in enumerate(move_history):
        row_num = index // 2
        move_number = row_num + 1

        if index % 2 == 0:
            num_text = ui_font.render(f"{move_number}.", True, (130, 135, 145))
            screen.blit(num_text, (panel_x + 20, 40 + row_num * 32))

        text = ui_font.render(move_text, True, (250, 250, 250))
        screen.blit(text, (panel_x + 70 + (index % 2) * 95, 40 + row_num * 32))

    clock.tick(60)
    pygame.display.flip()

pygame.quit()
