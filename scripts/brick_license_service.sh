#!/bin/sh
set -eu
mkdir -p /license /www/cgi-bin
if [ -d /license/license.key ]; then
  echo "License path is a directory; move it aside before starting." >&2
  exit 1
fi
if [ ! -f /license/license.key ]; then
  printf 'UNLICENSED\n' > /license/license.key
fi
chmod 644 /license/license.key
cat > /www/cgi-bin/license <<'CGI'
#!/bin/sh
reply() {
  printf 'Status: %s\r\nContent-Type: text/plain\r\nCache-Control: no-store\r\n\r\n' "$1"
}
if [ "$REQUEST_METHOD" != POST ]; then
  reply '405 Method Not Allowed'
  exit 0
fi
case "$CONTENT_LENGTH" in
  ''|*[!0-9]*) reply '400 Bad Request'; exit 0 ;;
esac
if [ "$CONTENT_LENGTH" -lt 20 ] || [ "$CONTENT_LENGTH" -gt 16384 ]; then
  reply '400 Bad Request'
  exit 0
fi
token=$(dd bs=1 count="$CONTENT_LENGTH" 2>/dev/null)
if [ "$token" = UNLICENSED ] || [ "$(printf '%s' "$token" | wc -c)" -lt 20 ]; then
  reply '400 Bad Request'
  exit 0
fi
# Write in place so the Edge containers retain their bind-mounted file.
if ! printf '%s\n' "$token" > /license/license.key; then
  reply '500 Internal Server Error'
  exit 0
fi
reply '200 OK'
CGI
chmod 755 /www/cgi-bin/license
exec httpd -f -p 8099 -h /www
