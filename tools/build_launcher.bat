@echo off
rem Builds "Actorsmith Studio.exe" with the C# compiler that comes with Windows.
cd /d "%~dp0.."
"%WINDIR%\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:winexe /optimize /win32icon:icons\studio.ico /reference:System.Windows.Forms.dll "/out:Actorsmith Studio.exe" tools\launcher.cs
