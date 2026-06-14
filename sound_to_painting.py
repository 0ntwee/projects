import numpy as np
import sounddevice as sd
from PIL import Image, ImageDraw
import argparse
import datetime
import math

def audio_to_vector_painting(minutes=5, canvas_size=(2000, 1500), bg_color=(10, 10, 30)):
    """
    Превращает живые звуки в абстрактную векторную картину.
    Каждый звуковой фрагмент рисует отрезок пути.
    """
    total_seconds = minutes * 60
    SAMPLE_RATE = 44100
    BLOCK_SIZE = 2048   # ~0.046 сек на один шаг
    steps = int(total_seconds * SAMPLE_RATE / BLOCK_SIZE)
    print(f"Будет нарисовано ~{steps} мазков")

    # Создаём холст
    img = Image.new('RGB', canvas_size, color=bg_color)
    draw = ImageDraw.Draw(img)

    # Начальная точка — центр холста
    x, y = canvas_size[0] // 2, canvas_size[1] // 2
    prev_freq = 440   # для вычисления изменения

    # Накопим все линии, чтобы потом сохранить (на случай прерывания)
    lines = []

    def audio_callback(indata, frames, time_info, status):
        nonlocal x, y, prev_freq
        mono = indata[:, 0]
        # Громкость (RMS)
        rms = np.sqrt(np.mean(mono**2)) + 1e-6
        # Нормализуем громкость для длины шага (0..100 пикселей)
        step_len = min(100, int(rms * 2000))

        # Доминирующая частота (берём FFT)
        fft = np.fft.rfft(mono * np.hanning(len(mono)))
        mag = np.abs(fft)
        freqs = np.fft.rfftfreq(len(mono), 1/SAMPLE_RATE)
        if np.max(mag) > 0:
            dominant_freq = freqs[np.argmax(mag)]
        else:
            dominant_freq = prev_freq
        # Нормализуем частоту от 0 до 1 (логарифмически, потому что слух)
        log_freq = np.log1p(dominant_freq) / np.log1p(20000)  # 20 кГц макс
        # Угол: 0° = вверх, 180° = вниз, низкие частоты -> 0°, высокие -> 180°
        angle = log_freq * math.pi

        # Шумность (spectral flatness) — для "дрожания"
        geometric_mean = np.exp(np.mean(np.log(mag + 1e-6)))
        arithmetic_mean = np.mean(mag)
        flatness = geometric_mean / (arithmetic_mean + 1e-6)
        jitter = (flatness - 0.5) * 0.5   # диапазон -0.25..+0.25 радиан

        angle += jitter

        # Цвет: от низкочастотного тёмно-синего до высокочастотного ярко-жёлтого
        r = int(100 + log_freq * 155)
        g = int(50 + log_freq * 205)
        b = int(200 - log_freq * 180)
        color = (r, g, b)

        # Новая точка
        new_x = x + step_len * math.cos(angle)
        new_y = y + step_len * math.sin(angle)
        # Не выходим за границы холста
        new_x = max(5, min(canvas_size[0]-5, new_x))
        new_y = max(5, min(canvas_size[1]-5, new_y))

        # Рисуем линию от (x,y) до (new_x, new_y)
        draw.line((x, y, new_x, new_y), fill=color, width=max(1, int(step_len / 10)))
        lines.append(((x, y, new_x, new_y), color))

        x, y = new_x, new_y
        prev_freq = dominant_freq

    print(f"Запись {minutes} минут. Говорите, пойте, хлопайте...")
    stream = sd.InputStream(samplerate=SAMPLE_RATE, channels=1, blocksize=BLOCK_SIZE, callback=audio_callback)
    stream.start()
    input("Нажмите Enter, чтобы прервать и сохранить картину (или подождите окончания времени)...\n")
    # В реальности нужен таймер. Сделаем цикл с ожиданием.
    # Но для простоты используем time.sleep после старта, а не input
    # Перепишем без input

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('-m', '--minutes', type=int, default=5, help='Длительность в минутах')
    parser.add_argument('-o', '--output', type=str, help='Имя выходного файла')
    args = parser.parse_args()

    total_seconds = args.minutes * 60
    SAMPLE_RATE = 44100
    BLOCK_SIZE = 2048
    steps = int(total_seconds * SAMPLE_RATE / BLOCK_SIZE)

    # Холст
    canvas_size = (2000, 1500)
    img = Image.new('RGB', canvas_size, color=(10, 10, 30))
    draw = ImageDraw.Draw(img)

    x, y = canvas_size[0] // 2, canvas_size[1] // 2
    prev_freq = 440.0

    def audio_callback(indata, frames, time_info, status):
        nonlocal x, y, prev_freq
        mono = indata[:, 0]
        rms = np.sqrt(np.mean(mono**2)) + 1e-6
        step_len = min(80, int(rms * 1600))

        fft = np.fft.rfft(mono * np.hanning(len(mono)))
        mag = np.abs(fft)
        freqs = np.fft.rfftfreq(len(mono), 1/SAMPLE_RATE)
        if np.max(mag) > 0:
            dom_freq = freqs[np.argmax(mag)]
        else:
            dom_freq = prev_freq
        log_freq = np.log1p(dom_freq) / np.log1p(20000)
        angle = log_freq * math.pi

        # Цвет: от низких (синий) к высоким (оранжевый)
        r = int(50 + log_freq * 205)
        g = int(80 + log_freq * 175)
        b = int(200 - log_freq * 150)
        color = (r, g, b)

        new_x = x + step_len * math.cos(angle)
        new_y = y + step_len * math.sin(angle)
        new_x = max(5, min(canvas_size[0]-5, new_x))
        new_y = max(5, min(canvas_size[1]-5, new_y))

        draw.line((x, y, new_x, new_y), fill=color, width=max(2, int(step_len/15)))
        x, y = new_x, new_y
        prev_freq = dom_freq

    print(f"🎧 Запись {args.minutes} мин. Холст {canvas_size[0]}x{canvas_size[1]}")
    print("Создаём уникальную векторную картину...")
    stream = sd.InputStream(samplerate=SAMPLE_RATE, channels=1, blocksize=BLOCK_SIZE, callback=audio_callback)
    stream.start()
    import time
    time.sleep(total_seconds)
    stream.stop()
    stream.close()

    filename = args.output if args.output else f"vector_sound_painting_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
    img.save(filename)
    print(f"✅ Готово! Картина сохранена: {filename}")

if __name__ == "__main__":
    main()
