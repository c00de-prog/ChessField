import pygame
import chess

pygame.init()
screen = pygame.display.set_mode((640, 640))
pygame.display.set_caption("ChessField")
running = True

sq_size = 640 // 8
light = (238, 214, 177)
dark = (184, 139, 94)

font = pygame.font.SysFont("segoeuisymbol", 55) 

UNICODE_PIECES = {
    "P": "♙", "N": "♘", "B": "♗", "R": "♖", "Q": "♕", "K": "♔",
    "p": "♟", "n": "♞", "b": "♝", "r": "♜", "q": "♛", "k": "♚",
}

board = chess.Board()

while running:
    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            running = False
    
    for row in range(8):
        for col in range (8):
            color = light if (row + col) % 2 == 0 else dark 
            rect = pygame.Rect(col * sq_size, row * sq_size, sq_size, sq_size)
            pygame.draw.rect(screen, color, rect)

            # Convert screen (col, row) to python-chess square index (rank 0 is at the bottom)
            sq = chess.square(col, 7 - row)
            # Fetch the piece standing on this square, or None if empty
            piece = board.piece_at(sq)


            if piece is not None:
                symbol = UNICODE_PIECES[piece.symbol()]
                surf = font.render(symbol, True, (20, 20, 20))
                screen.blit(surf, surf.get_rect(center=rect.center))

    pygame.display.flip()

pygame.quit()