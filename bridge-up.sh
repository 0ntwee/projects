#!/bin/bash
# Временно поднимаем мост между eth0 и eth1 (замените имена, если другие)

# В начале скрипта
if ip link show br0 &>/dev/null; then
    sudo ip link delete br0
fi

# 1. Удаляем старые IP на физических интерфейсах (чтобы не мешали)
sudo ip addr flush dev enp0s31f6
sudo ip addr flush dev enx4c364e3cbade

# 2. Создаём мост и добавляем в него порты
sudo ip link add name br0 type bridge
sudo ip link set enp0s31f6 master br0
sudo ip link set enx4c364e3cbade master br0

# 3. Поднимаем все интерфейсы
sudo ip link set br0 up
sudo ip link set enp0s31f6 up
sudo ip link set enx4c364e3cbade up

# 4. Получаем IP по DHCP для моста (от вашего роутера)
sudo dhclient -v br0

echo "Мост настроен! Второй ноутбук должен получить интернет."
