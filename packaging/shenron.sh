#!/bin/sh
# Installed as /usr/bin/shenron. Generated output goes to the current directory
# and $SHENRON_HOME (default ~/SHENRON), never to the read-only install tree.
PYTHONPATH="/usr/share/shenron/vendor${PYTHONPATH:+:$PYTHONPATH}"
SHENRON_REPORT_DIR="${SHENRON_REPORT_DIR:-reports}"
export PYTHONPATH SHENRON_REPORT_DIR
exec /usr/bin/python3 /usr/share/shenron/shenron.py "$@"
