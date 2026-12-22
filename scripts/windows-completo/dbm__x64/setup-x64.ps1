$ErrorActionPreference = 'Continue'
$w = 'C:\Users\<usuario>\dbm-windows'; Set-Location $w
$nat = "$w\mesa-out-g16-d3d"
$tools = "$w\x64dep\tools"; New-Item -ItemType Directory -Force $tools | Out-Null
Copy-Item "$nat\src\compiler\clc\mesa_clc.exe","$nat\src\compiler\spirv\vtn_bindgen2.exe","$nat\src\aurora\clc\asahi_clc.exe" $tools -Force
$env:Path = "$tools;$w\toolchain\mesa\venv\Scripts;$w\toolchain\mesa\winflexbison;$w\toolchain\llvm-mingw-20261117-ucrt-aarch64\bin;$w\toolchain\msys64\clangarm64\bin;$w\toolchain\msys64\usr\bin;$env:Path"
$env:PKG_CONFIG_PATH = "$w\toolchain\msys64\clangarm64\lib\pkgconfig"
$env:CC = 'clang'; $env:CXX = 'clang++'
$inc = ($w + '\x64dep\include').Replace('\','/'); $lib = ($w + '\x64dep\lib').Replace('\','/')
$opts = @('setup','mesa-out-x64','mesa-src','--cross-file',"$w\x64dep\cross-x64.ini",'--native-file',"$w\toolchain\mesa\native-llvm-mingw-arm64.ini",
 '--buildtype=release','-Dgallium-drivers=aurora','-Dvulkan-drivers=aurora','-Dopengl=false','-Dgles1=disabled','-Dgles2=disabled','-Degl=disabled','-Dgbm=disabled','-Dglx=disabled',
 '-Dplatforms=windows','-Dbuild-tests=false','-Dxmlconfig=disabled','-Dexpat=disabled','-Dzstd=disabled','-Dvalgrind=disabled','-Dlibunwind=disabled','-Dmin-windows-version=10',
 '-Dllvm=disabled','-Dzlib=disabled','-Dshader-cache=disabled','-Dmesa-clc=system','-Dprecomp-compiler=system',
 "-Dc_args=-mno-ms-bitfields -I$inc","-Dcpp_args=-mno-ms-bitfields -I$inc",
 "-Dc_link_args=-L$lib -lmman -static-libgcc","-Dcpp_link_args=-L$lib -lmman -static-libgcc -static-libstdc++",
 "-Daurora-d3d11-winddk-dir=$w\toolchain\mesa\g16-ddi-headers")
if (Test-Path mesa-out-x64) { Remove-Item -Recurse -Force mesa-out-x64 }
& meson @opts 2>&1 | select -Last 25
"meson rc=$LASTEXITCODE"
