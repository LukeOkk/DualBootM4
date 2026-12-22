Get-Content C:\Users\<usuario>\dbm\d3d11.log -Tail 400 | Select-String "DBM|FAILED|SetError|CreateDevice|SHARED|PRESENT" | select -Last 8 | % Line
