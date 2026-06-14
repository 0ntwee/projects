#!/bin/sh
# Простое шифрование через openssl (если есть) или base64+xor

KEY="gemini-2026-arlequin-ereb"  # В реальности — из env или TPM

encrypt_log() {
    local file="$1"
    if command -v openssl >/dev/null 2>&1; then
        openssl enc -aes-256-cbc -salt -pbkdf2 -pass pass:"$KEY" -in "$file" -out "$file.enc"
        rm -f "$file"
        echo "🔐 Encrypted: $file → $file.enc"
    else
        # Fallback: base64 (не крипто, но не читается глазами)
        base64 "$file" > "$file.b64"
        rm -f "$file"
        echo "🔐 Obfuscated: $file → $file.b64"
    fi
}

decrypt_log() {
    local file="$1"
    if [ -f "$file.enc" ]; then
        openssl enc -aes-256-cbc -d -pbkdf2 -pass pass:"$KEY" -in "$file.enc" -out "$file.dec"
    elif [ -f "$file.b64" ]; then
        base64 -d "$file.b64" > "$file.dec"
    fi
}

# Авто-шифрование при выходе из probe.sh
trap 'encrypt_log /workspace/ereb.log; encrypt_log /workspace/arlequin.log' EXIT
