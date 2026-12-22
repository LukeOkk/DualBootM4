Set-Location C:\Users\<usuario>\dbm
'x64 enum: ' + ((cmd /c "vk-enum-x64.exe 2>&1" | select -Last 2) -join ' | ')
'x64 blend: ' + (cmd /c "vk-blend-x64.exe 2>&1" | select -Last 1)
'x64 tex: ' + (cmd /c "vk-tex-x64.exe 2>&1" | select -Last 1)
'a64 blend: ' + (cmd /c "vk-blend.exe 2>&1" | select -Last 1)
'a64 tex: ' + (cmd /c "vk-tex.exe 2>&1" | select -Last 1)
