#!/bin/bash
# Скрипт для раздачи интернета через Ethernet с маршрутизацией в Amnezia VPN (tun2)
# Запускать от root: sudo ./share_vpn.sh

set -e

# --- НАСТРОЙКИ ---
# Интерфейс, на который раздаём интернет (Ethernet-порт)
LAN_IFACE="enp0s31f6"  # ЗАМЕНИТЕ на ваш Ethernet-интерфейс (например, enp0s20f0u3u1u1)
# Интерфейс, через который ноутбук получает интернет (Wi-Fi)
WAN_IFACE="wlp1s0"     # ЗАМЕНИТЕ на ваш Wi-Fi интерфейс
# VPN-интерфейс Amnezia
VPN_IFACE="tun2"
# Подсеть для раздачи (выберите свободную)
LAN_NET="192.168.50.0/24"
LAN_IP="192.168.50.1"
DHCP_RANGE_START="192.168.50.10"
DHCP_RANGE_END="192.168.50.100"
# DNS-сервер, который будет выдаваться клиенту. Можно указать публичный (1.1.1.1) или DNS вашего VPN.
DNS_SERVER="1.1.1.1"
# --- КОНЕЦ НАСТРОЕК ---

if [[ $EUID -ne 0 ]]; then
   echo "Этот скрипт нужно запускать от имени root (sudo)."
   exit 1
fi

echo "=== 1. Включаем IP-форвардинг ==="
sysctl -w net.ipv4.ip_forward=1

echo "=== 2. Настраиваем IP-адрес на интерфейсе $LAN_IFACE ==="
# Удаляем старый IP, если есть, и назначаем новый
ip addr flush dev "$LAN_IFACE"
ip addr add "$LAN_IP/24" dev "$LAN_IFACE"
ip link set "$LAN_IFACE" up

echo "=== 3. Настраиваем NAT и правила FORWARD (iptables) ==="
# Очищаем старые правила, если скрипт запускается повторно
iptables -t nat -D POSTROUTING -s "$LAN_NET" -o "$VPN_IFACE" -j MASQUERADE 2>/dev/null || true
iptables -D FORWARD -i "$LAN_IFACE" -o "$VPN_IFACE" -j ACCEPT 2>/dev/null || true
iptables -D FORWARD -i "$VPN_IFACE" -o "$LAN_IFACE" -m state --state RELATED,ESTABLISHED -j ACCEPT 2>/dev/null || true

# Добавляем правила
# Разрешаем форвардинг из LAN в VPN
iptables -A FORWARD -i "$LAN_IFACE" -o "$VPN_IFACE" -j ACCEPT
# Разрешаем обратный трафик (установленные соединения)
iptables -A FORWARD -i "$VPN_IFACE" -o "$LAN_IFACE" -m state --state RELATED,ESTABLISHED -j ACCEPT
# Маскарадинг (NAT) для трафика из LAN, уходящего в VPN
iptables -t nat -A POSTROUTING -s "$LAN_NET" -o "$VPN_IFACE" -j MASQUERADE

echo "=== 4. Настраиваем dnsmasq (DHCP-сервер) ==="
# Создаём отдельный конфиг для dnsmasq, чтобы не трогать системный
cat > /etc/dnsmasq.d/vpn-share.conf <<EOF
# Конфигурация dnsmasq для раздачи через $LAN_IFACE
interface=$LAN_IFACE
bind-interfaces
dhcp-range=$DHCP_RANGE_START,$DHCP_RANGE_END,12h
dhcp-option=option:router,$LAN_IP
dhcp-option=option:dns-server,$DNS_SERVER
# Отключаем DNS-сервер dnsmasq, если он не нужен (клиент будет использовать $DNS_SERVER)
port=0
EOF

# Перезапускаем dnsmasq, чтобы применить настройки
systemctl restart dnsmasq || service dnsmasq restart

echo "=== ГОТОВО ==="
echo "Ноутбук раздаёт интернет на интерфейс $LAN_IFACE."
echo "Подключите конечное устройство кабелем. Оно должно получить IP из диапазона $DHCP_RANGE_START-$DHCP_RANGE_END."
echo "Шлюз: $LAN_IP, DNS: $DNS_SERVER"
echo ""
echo "Для отключения раздачи выполните:"
echo "  sudo systemctl stop dnsmasq"
echo "  sudo iptables -t nat -D POSTROUTING -s $LAN_NET -o $VPN_IFACE -j MASQUERADE"
echo "  sudo iptables -D FORWARD -i $LAN_IFACE -o $VPN_IFACE -j ACCEPT"
echo "  sudo iptables -D FORWARD -i $VPN_IFACE -o $LAN_IFACE -m state --state RELATED,ESTABLISHED -j ACCEPT"
echo "  sudo ip addr flush dev $LAN_IFACE"
