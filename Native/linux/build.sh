#!/bin/sh
set -eu
cd "$(dirname "$0")"
cc -std=gnu11 -O3 -Wall -Wextra -shared -fPIC camera.c -o libCamStudioVirtualCamera.so
cc -std=gnu11 -O3 -Wall -Wextra -shared -fPIC preview.c -lswscale -o libCamStudioPreview.so
