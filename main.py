import pygame

pygame.init()
screen = pygame.display.set_mode((640, 640))
pygame.display.set_caption("ChessField")
running = True
sq_size = 640 // 8
light = (238, 214, 177)
dark = (184, 139, 94)

while running:
    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            running = False
    
    for row in range(8):
        for col in range (8):
            color = light if (row + col) % 2 == 0 else dark 
            rect = pygame.Rect(col * sq_size, row * sq_size, sq_size, sq_size)
            pygame.draw.rect(screen, color, rect)
    
    pygame.display.flip()

pygame.quit()