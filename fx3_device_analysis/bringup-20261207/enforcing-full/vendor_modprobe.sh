#!/vendor/bin/sh
read -r linux label release rest < /proc/version || exit 1
case "$linux $label $release" in
    'Linux version 5.15.197-o-g5f6c469e916c-dirty')
        exec /vendor/bin/modprobe "$@"
        ;;
esac
exit 0
