import pygame
import numpy as np
import sounddevice as sd
import argparse
import datetime
import math
import queue

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('-m', '--minutes', type=int, default=1)
    parser.add_argument('-o', '--output', type=str)
    args = parser.parse_args()

    total_seconds = args.minutes * 60
    SAMPLE_RATE = 44100
    BLOCK_SIZE = 2048

    # Pygame
    pygame.init()
    W, H = 1600, 1200
    screen = pygame.display.set_mode((W, H))
    pygame.display.set_caption("Звуковая живопись")
    bg_color = (10, 10, 30)
    screen.fill(bg_color)

    draw_queue = queue.Queue()
    x, y = W // 2, H // 2
    prev_freq = 440.0

    def audio_callback(indata, frames, time_info, status):
        nonlocal x, y, prev_freq
        mono = indata[:, 0]
        rms = np.sqrt(np.mean(mono**2)) + 1e-6
        step_len = min(80, int(rms * 1600))

        fft = np.fft.rfft(mono * np.hanning(len(mono)))
        mag = np.abs(fft)
        freqs = np.fft.rfftfreq(len(mono), 1/SAMPLE_RATE)
        dom_freq = freqs[np.argmax(mag)] if np.max(mag) > 0 else prev_freq
        log_freq = np.log1p(dom_freq) / np.log1p(20000)
        angle = log_freq * math.pi

        r = int(50 + log_freq * 205)
        g = int(80 + log_freq * 175)
        b = int(200 - log_freq * 150)
        color = (r, g, b)

        new_x = x + step_len * math.cos(angle)
        new_y = y + step_len * math.sin(angle)
        new_x = max(5, min(W-5, new_x))
        new_y = max(5, min(H-5, new_y))

        draw_queue.put(((int(x), int(y)), (int(new_x), int(new_y)), color, max(2, step_len//15)))
        x, y = new_x, new_y
        prev_freq = dom_freq

    print(f"🎧 Запись {args.minutes} мин. Смотрите в окно!")
    stream = sd.InputStream(samplerate=SAMPLE_RATE, channels=1, blocksize=BLOCK_SIZE, callback=audio_callback)
    stream.start()

    start_time = pygame.time.get_ticks()
    running = True
    while running and (pygame.time.get_ticks() - start_time) < total_seconds * 1000:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False

        # Отрисовка всех накопленных отрезков
        try:
            while True:
                start_pos, end_pos, color, width = draw_queue.get_nowait()
                pygame.draw.line(screen, color, start_pos, end_pos, width)
        except queue.Empty:
            pass

        pygame.display.flip()
        pygame.time.wait(10)  # небольшая пауза для снижения нагрузки на CPU

    stream.stop()
    stream.close()

    filename = args.output or f"pygame_sound_painting_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
    pygame.image.save(screen, filename)
    print(f"✅ Картина сохранена: {filename}")
    pygame.quit()

if __name__ == "__main__":
    main()
