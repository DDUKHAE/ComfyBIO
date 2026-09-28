set -e
export PATH=/home/ydj/miniforge3/envs/r331_build/bin:/usr/bin:/bin
export CC=/home/ydj/miniforge3/envs/r331_build/bin/gcc CXX=/home/ydj/miniforge3/envs/r331_build/bin/g++ F77=/home/ydj/miniforge3/envs/r331_build/bin/gfortran FC=/home/ydj/miniforge3/envs/r331_build/bin/gfortran
export CPPFLAGS="-I/home/ydj/miniforge3/envs/r331_build/include" CFLAGS="-O2 -fcommon" CXXFLAGS="-O2" FFLAGS="-O2" FCFLAGS="-O2"
export LDFLAGS="-L/home/ydj/miniforge3/envs/r331_build/lib -Wl,-rpath,/home/ydj/miniforge3/envs/r331_build/lib"
export PKG_CONFIG_PATH=/home/ydj/miniforge3/envs/r331_build/lib/pkgconfig
cd /home/ydj/main/ComfyUI/custom_nodes/ComfyBioWMS/_runs/rbuild/R-3.3.1
./configure --prefix=/home/ydj/main/ComfyUI/custom_nodes/ComfyBioWMS/_runs/opt/R-3.3.1 --with-x=no --with-cairo=no --with-libpng=no --with-jpeglib=no --with-libtiff=no --with-readline=yes --with-recommended-packages=yes --enable-R-shlib=no --without-tcltk
make -j 32
make install
echo BUILD_DONE
