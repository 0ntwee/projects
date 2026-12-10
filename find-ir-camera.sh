#!/bin/bash

CONFIG_FILE="/etc/gaze/config.toml"
FOUND_DEV=""

for dev in /dev/video*; do
    # Проверяем, что устройство существует
    if ! v4l2-ctl -d "$dev" --all &>/dev/null; then
        continue
    fi

    # Получаем список форматов
    formats=$(v4l2-ctl -d "$dev" --list-formats-ext 2>/dev/null)

    # Проверяем наличие YUYV и 340x340
    if echo "$formats" | grep -q "YUYV" && echo "$formats" | grep -q "340x340"; then
        # Проверяем, что нет MJPG
        if ! echo "$formats" | grep -q "MJPG"; then
            # Проверяем драйвер uvcvideo (чтобы исключить IPU3)
            driver=$(v4l2-ctl -d "$dev" --all 2>/dev/null | grep "Driver name" | awk -F: '{print $2}' | tr -d ' ')
            if [ "$driver" = "uvcvideo" ]; then
                FOUND_DEV="$dev"
                break
            fi
        fi
    fi
done

if [ -n "$FOUND_DEV" ]; then
    echo "Найдена IR-камера: $FOUND_DEV"
    sudo sed -i "s|^ir = .*|ir = \"$FOUND_DEV\"|" "$CONFIG_FILE"
    sudo systemctl restart gazed
    echo "Конфиг обновлён, Gaze перезапущен."
else
    echo "IR-камера не найдена."
    exit 1
fi
