# R 3.3.1 from source with the r331_build conda toolchain (docs: runs/deviations.md §1).
# Env: REPO (repo root; default: four levels up from this file), CONDA_BASE (default: conda info --base),
#      R_BUILD_ENV (default $CONDA_BASE/envs/r331_build), R331_SRC (default $REPO/_runs/rbuild/R-3.3.1),
#      R331_HOME (install prefix, default $REPO/_runs/opt/R-3.3.1).
set -e
REPO="${REPO:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)}"
CONDA_BASE="${CONDA_BASE:-$(conda info --base)}"
R_BUILD_ENV="${R_BUILD_ENV:-$CONDA_BASE/envs/r331_build}"
R331_SRC="${R331_SRC:-$REPO/_runs/rbuild/R-3.3.1}"
R331_HOME="${R331_HOME:-$REPO/_runs/opt/R-3.3.1}"
B=$R_BUILD_ENV
export PATH=$B/bin:/usr/bin:/bin
export CC=$B/bin/gcc CXX=$B/bin/g++ F77=$B/bin/gfortran FC=$B/bin/gfortran
export CPPFLAGS="-I$B/include" CFLAGS="-O2 -fcommon" CXXFLAGS="-O2" FFLAGS="-O2" FCFLAGS="-O2"
export LDFLAGS="-L$B/lib -Wl,-rpath,$B/lib"
export PKG_CONFIG_PATH=$B/lib/pkgconfig
cd "$R331_SRC"
./configure --prefix="$R331_HOME" --with-x=no --with-cairo=no --with-libpng=no --with-jpeglib=no --with-libtiff=no --with-readline=yes --with-recommended-packages=yes --enable-R-shlib=no --without-tcltk
make -j 32
make install
echo BUILD_DONE
