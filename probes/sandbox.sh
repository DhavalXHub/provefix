#!/usr/bin/env bash
# Shows whether bubblewrap can lock up a separate user on this runner.
set -u
echo "kernel: $(uname -r)"; . /etc/os-release; echo "os: $PRETTY_NAME"
echo "cpus: $(nproc)"; free -g | sed -n 2p; df -h / | tail -1
sysctl kernel.apparmor_restrict_unprivileged_userns kernel.unprivileged_userns_clone 2>&1
command -v bwrap || { sudo apt-get update -qq; sudo apt-get install -y -qq bubblewrap >/dev/null; }
bwrap --version; ls /etc/apparmor.d | grep -i -E 'bwrap|userns' || echo "no bwrap apparmor profile"
sudo useradd --system --create-home --shell /usr/sbin/nologin pfsandbox
sudo install -d -o pfsandbox -g pfsandbox /srv/pfwork
box() {
  sudo -u pfsandbox env -i PATH=/usr/bin:/bin bwrap --unshare-all --die-with-parent --new-session --clearenv \
    --setenv PATH /usr/bin:/bin --setenv HOME /work --ro-bind /usr /usr --symlink usr/bin /bin --symlink usr/lib /lib \
    --symlink usr/lib64 /lib64 --proc /proc --dev /dev --tmpfs /tmp --bind /srv/pfwork /work --chdir /work "$@"
}
check() { local want=$1 name=$2; shift 2; if box "$@" >/tmp/out 2>&1; then got=ok; else got=refused; fi
  [ "$got" = "$want" ] && r=PASS || { r=FAIL; bad=1; }; echo "$r $name (wanted $want, got $got): $(head -c 160 /tmp/out | tr '\n' ' ')"; }
bad=0
export PROBE_SECRET=should-not-be-seen
check ok      "starts at all"            /usr/bin/id
check ok      "can write its folder"     /bin/sh -c 'echo hi > /work/a && cat /work/a'
check refused "cannot write the system"  /bin/sh -c 'echo hi > /usr/a'
check refused "cannot see the home dir"  /bin/ls /home/runner
check refused "has no network (IP)"      /usr/bin/curl -sS --max-time 5 http://1.1.1.1
check refused "has no metadata service"  /usr/bin/curl -sS --max-time 5 http://169.254.169.254/metadata/instance
check refused "has no DNS"               /usr/bin/getent hosts github.com
check refused "cannot use sudo"          /usr/bin/sudo -n true
check refused "sees no secret in env"    /bin/sh -c 'env | grep PROBE_SECRET'
check refused "sees no other process"    /bin/sh -c 'cat /proc/[0-9]*/comm | grep -v -x -E "bwrap|sh|cat|grep"'
exit $bad
