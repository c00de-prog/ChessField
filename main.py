import pygame
import chess

pygame.init()
screen = pygame.display.set_mode((924, 640), pygame.RESIZABLE)
pygame.display.set_caption("ChessField")
clock = pygame.time.Clock()

window = pygame.Window.from_display_module()
window.minimum_size = (924,640)
window.maximize()

running = True


sq_size = min(screen.get_size()) // 8

# Size of a single square on the 8x8 board
light = (238, 214, 177)
dark = (184, 139, 94)

# Selection and error-highlight state
selected_sq = None   # Index of the selected piece (0..63), or None
flash_sq = None      # Square where the illegal move attempt happened
flash_until = 0      # Timestamp (ms) until the red highlight stays visible

font = pygame.font.SysFont("segoeuisymbol", 55)
ui_font = pygame.font.SysFont("sfprodisplay", 28, bold=True)

UNICODE_PIECES = {
    "P": "♙", "N": "♘", "B": "♗", "R": "♖", "Q": "♕", "K": "♔",
    "p": "♟", "n": "♞", "b": "♝", "r": "♜", "q": "♛", "k": "♚",
}


board = chess.Board()
move_history = []

while running:
    # Handle input events
    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            running = False
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            x, y = event.pos
            col = x // sq_size
            row = y // sq_size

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

    board_area_width = int(w * 0.7)
    sq_size = min(board_area_width, h) // 8
    board_px = sq_size * 8  

   
    panel_rect = pygame.Rect(board_px, 0, w - board_px, h)
    pygame.draw.rect(screen, (43, 46, 54), panel_rect)
                
    # Draw board squares, highlights, and pieces
    for row in range(8):
        for col in range(8):
            color = light if (row + col) % 2 == 0 else dark
            rect = pygame.Rect(col * sq_size, row * sq_size, sq_size, sq_size)
            pygame.draw.rect(screen, color, rect)
            check = board.is_check()


            sq = chess.square(col, 7 - row)
            piece = board.piece_at(sq)

            # Yellow border for the selected piece
            if sq == selected_sq:
                pygame.draw.rect(screen, (246, 246, 105), rect, 4)

            if selected_sq is not None:
                for move in board.legal_moves:
                    if move.from_square == selected_sq:
                        if move.to_square == sq:
                            pygame.draw.circle(screen, (70, 120, 85), rect.center, sq_size // 10)

            # Red border on illegal move while the timer is still active
            if flash_sq is not None and pygame.time.get_ticks() < flash_until:
                if flash_sq == sq:
                    pygame.draw.rect(screen, (220, 60, 60), rect, 4)

            if check == True:
                if sq == board.king(board.turn):
                        pygame.draw.rect(screen, (220, 60, 60), rect, 4)



            if board.is_checkmate():
                winner = not board.turn
                if winner == chess.WHITE:
                    text = font.render("Checkmate! White Won!!", True, (21, 184, 209))
                    text_c = text.get_rect(center=screen.get_rect().center)
                    screen.blit(text, text_c)
                else:
                    text = font.render("Checkmate! Black Won!!", True, (21, 184, 209))
                    text_c = text.get_rect(center=screen.get_rect().center)
                    screen.blit(text, text_c)
            

            # Draw the piece over the square and borders
            if piece is not None:
                symbol = UNICODE_PIECES[piece.symbol()]
                surf = font.render(symbol, True, (20, 20, 20))
                screen.blit(surf, surf.get_rect(center=rect.center))

    # Reset the error timer outside the board loops so frame state stays consistent
    if flash_sq is not None and pygame.time.get_ticks() >= flash_until:
        flash_sq = None
        flash_until = 0
    for index, move_text in enumerate(move_history):
        text = ui_font.render(move_text, True, (250, 250, 250))
        screen.blit(text, (board_px + 100 + (index % 2) * 150, 40 +(index // 2) * 30 ))
        row_num = index // 2 
        move_number = row_num + 1
        if index % 2 == 0:
            num_text = ui_font.render(f"{move_number}.", True, (130, 135, 145))
            screen.blit(num_text, (board_px + 20, 40 + row_num * 30))   
    
    clock.tick(60)
    pygame.display.flip()

pygame.quit()