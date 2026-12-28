#!/bin/tcsh -f
if ( $#argv != 1 ) then
    echo "Usage: $0 /absolute/path/config.yml"
    exit 2
endif
set bindir = "$0:h"
exec "$bindir/DRM_Revision" serve --config "$argv[1]"
