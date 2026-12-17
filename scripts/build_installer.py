import os
import shutil
import subprocess
import tempfile
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DIST_DIR = BASE_DIR / "dist"
PAYLOAD_ZIP = DIST_DIR / "Мониторинг-цен-Windows.zip"
SETUP_PS1 = BASE_DIR / "scripts" / "installer" / "setup.ps1"
OUTPUT_EXE = DIST_DIR / "Мониторинг-цен-Setup.exe"


def build_sed(stage_dir: Path) -> Path:
    sed_path = stage_dir / "installer.sed"
    temp_exe = stage_dir / "output.exe"
    sed = f"""[Version]
Class=IEXPRESS
SEDVersion=3
[Options]
PackagePurpose=InstallApp
ShowInstallProgramWindow=1
HideExtractAnimation=0
UseLongFileName=1
InsideCompressed=0
CAB_FixedSize=0
CAB_ResvCodeSigning=0
RebootMode=N
InstallPrompt=%InstallPrompt%
DisplayLicense=%DisplayLicense%
FinishMessage=%FinishMessage%
TargetName=%TargetName%
FriendlyName=%FriendlyName%
AppLaunched=%AppLaunched%
PostInstallCmd=%PostInstallCmd%
AdminQuietInstCmd=%AdminQuietInstCmd%
UserQuietInstCmd=%UserQuietInstCmd%
SourceFiles=SourceFiles
[Strings]
InstallPrompt=
DisplayLicense=
FinishMessage=Setup complete!
TargetName={temp_exe}
FriendlyName=Catalog Price Monitor
AppLaunched=powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File setup.ps1
PostInstallCmd=<None>
AdminQuietInstCmd=
UserQuietInstCmd=
FILE0="setup.ps1"
FILE1="payload.zip"
[SourceFiles]
SourceFiles0={stage_dir}\\
[SourceFiles0]
%FILE0%=
%FILE1%=
"""
    sed_path.write_bytes(sed.encode("ascii"))
    return sed_path


def main() -> None:
    if not PAYLOAD_ZIP.exists():
        raise FileNotFoundError(f"Сначала соберите {PAYLOAD_ZIP} через scripts/build_windows_app.py")

    iexpress = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "iexpress.exe")
    with tempfile.TemporaryDirectory(prefix="catalog_sfx_") as tmp:
        stage_dir = Path(tmp)
        shutil.copy2(SETUP_PS1, stage_dir / "setup.ps1")
        shutil.copy2(PAYLOAD_ZIP, stage_dir / "payload.zip")
        sed_path = build_sed(stage_dir)

        print("Running IExpress...", flush=True)
        subprocess.run(
            [iexpress, "/N", "/Q", "/M", str(sed_path)],
            cwd=str(stage_dir),
            check=True,
            timeout=600,
        )

        built_exe = stage_dir / "output.exe"
        if not built_exe.exists():
            raise RuntimeError("IExpress завершился без создания установщика")

        DIST_DIR.mkdir(exist_ok=True)
        if OUTPUT_EXE.exists():
            OUTPUT_EXE.unlink()
        shutil.move(str(built_exe), str(OUTPUT_EXE))

    size_mb = OUTPUT_EXE.stat().st_size / (1024 * 1024)
    print(f"Installer ready: {OUTPUT_EXE} ({size_mb:.1f} MB)")


if __name__ == "__main__":
    main()
