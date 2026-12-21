# put.sh FILE NAME ...: copies files to /root/apps on the Kindle, checks them, keeps NAME.prev, swaps them in.
set -e
while [ $# -gt 0 ]; do f=$1; n=$2; shift 2; s=$(shasum -a 256 "$f" | cut -d' ' -f1)
ssh -o BatchMode=yes -o ConnectTimeout=6 kindle-usb "cat > /root/apps/$n.new" < "$f"
ssh -o BatchMode=yes kindle-usb "cd /root/apps; [ \"\$(sha256sum $n.new | cut -d' ' -f1)\" = $s ] || { rm -f $n.new; echo bad copy of $n; exit 1; }; chmod 755 $n.new; [ ! -f $n ] || cp -p $n $n.prev; mv $n.new $n; sync; sha256sum $n $n.prev 2>/dev/null | cut -c1-12,65-"
done
