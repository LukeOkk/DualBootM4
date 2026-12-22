Set-Location C:\Users\<usuario>\dbm
"--- vk-fill"; .\vk-fill.exe 2>&1 | Select-String "RESULTADO|FALLO|registry files"
"--- vk-tex"; .\vk-tex.exe 2>&1 | Select-String "RESULTADO|FALLO|malos|registry files"
