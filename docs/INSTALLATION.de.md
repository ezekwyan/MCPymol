# MCPymol installieren: Schritt für Schritt

MCPymol verbindet Claude mit PyMOL: Strukturen lassen sich in normaler Sprache laden, darstellen und auswerten. Die Installation umfasst zwei Teile auf demselben Rechner: ein Plugin in PyMOL und ein Programm, das Claude startet.

## Voraussetzungen

- Windows 10 oder neuer (macOS und Linux: siehe unten)
- Claude Code oder Claude Desktop mit eigenem Konto
- Internetzugang zu GitHub, PyPI und RCSB
- PyMOL mit eingebettetem Python 3.10 oder neuer. Zur Prüfung in die PyMOL-Befehlszeile eingeben:

```python
import sys; print(sys.version)
```

**Wichtig:** Nicht `uv tool install mcpymol` ohne Adresse verwenden. Dieser Befehl installiert eine andere Version von PyPI.

## Installation unter Windows

Alle Befehle gehören in die PowerShell, sofern nichts anderes angegeben ist.

### Schritt 1: PyMOL installieren

Wer bereits ein passendes PyMOL hat, fährt mit Schritt 2 fort.

Zuerst [Miniforge](https://github.com/conda-forge/miniforge/releases/latest/download/Miniforge3-Windows-x86_64.exe) herunterladen und mit den Standardeinstellungen installieren. Danach im Startmenü «Miniforge Prompt» öffnen und ausführen:

```bash
conda create -n pymol -c conda-forge pymol-open-source
```

PyMOL wird künftig im Miniforge Prompt so gestartet:

```bash
conda activate pymol
pymol
```

### Schritt 2: uv installieren

uv installiert MCPymol und lädt bei Bedarf ein passendes Python.

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

Danach die PowerShell schliessen und neu öffnen.

### Schritt 3: MCPymol installieren

```powershell
uv tool install "mcpymol[print] @ https://github.com/ezekwyan/MCPymol/archive/refs/heads/main.zip"
uv tool update-shell
```

Die PowerShell erneut schliessen und öffnen. Dieser Befehl muss nun einen Pfad ausgeben, der auf `mcpymol.exe` endet:

```powershell
(Get-Command mcpymol).Source
```

### Schritt 4: Plugin in PyMOL einrichten

**Nur bei Umlauten oder Akzenten im Windows-Benutzernamen** (zum Beispiel `C:\Users\Jürg`) zuerst diese Zeile im selben Fenster ausführen:

```powershell
$env:PYTHONUTF8 = "1"
```

Dann für alle:

```powershell
mcpymol --install-plugin
```

PyMOL neu starten. Im Textfenster von PyMOL muss diese Zeile erscheinen:

```
MCPymol Native Plugin listening on 127.0.0.1:9876
```

### Schritt 5: Claude verbinden

Nur die Variante ausführen, die verwendet wird.

**Variante A: Claude Code**

```powershell
claude mcp add --scope user mcpymol (Get-Command mcpymol).Source
claude mcp list
```

In der Liste muss `mcpymol` als verbunden erscheinen. Danach eine neue Claude-Code-Sitzung starten.

**Variante B: Claude Desktop**

1. Den Programmpfad in der richtigen Schreibweise (doppelte Backslashes, mit Anführungszeichen) ausgeben lassen und kopieren:

```powershell
(Get-Command mcpymol).Source | ConvertTo-Json
```

2. Die Konfigurationsdatei suchen. Ihr Ort hängt davon ab, wie Claude Desktop installiert wurde:

```powershell
Get-ChildItem "$env:APPDATA\Claude", "$env:LOCALAPPDATA\Packages\Claude_*", "$env:LOCALAPPDATA\Claude-Data" -Filter claude_desktop_config.json -Recurse -ErrorAction SilentlyContinue | Select-Object FullName, LastWriteTime
```

3. Die Datei mit dem Editor öffnen und den Eintrag `mcpServers` ergänzen. Den Beispielpfad durch die Ausgabe aus Punkt 1 ersetzen. Bestehende Einträge bleiben erhalten und werden durch Kommas getrennt.

```json
{
  "mcpServers": {
    "mcpymol": {
      "command": "C:\\Users\\NAME\\.local\\bin\\mcpymol.exe"
    }
  }
}
```

4. Claude Desktop vollständig beenden, auch über das Symbol im Infobereich der Taskleiste, und neu starten. Das Fenster zu schliessen genügt nicht.

Werden mehrere Dateien gefunden, ist nicht eindeutig, welche die App liest. Dann den Eintrag zuerst in der zuletzt geänderten Datei ergänzen und testen.

### Schritt 6: Testen

PyMOL muss geöffnet sein. Dann in Claude eingeben:

> Lade mit mcpymol die Struktur 1UBQ und zeige mir ein Rendering.

Die Installation ist erfolgreich, wenn Ubiquitin im PyMOL-Fenster erscheint. Künftig genügt es, zuerst PyMOL und dann Claude zu starten.

## Abweichungen unter macOS und Linux

Der Ablauf bleibt gleich; diese Befehle ersetzen jene für Windows im Terminal.

| Schritt | macOS | Linux |
| --- | --- | --- |
| 1: PyMOL | `brew install pymol` | `conda install -c conda-forge pymol-open-source` |
| 2: uv | `curl -LsSf https://astral.sh/uv/install.sh \| sh` | wie macOS |
| 3: MCPymol | wie Windows | wie Windows, für den 3D-Druck zusätzlich `sudo apt-get install libopengl0` |
| 3: Pfad prüfen | `which mcpymol` | `which mcpymol` |
| 4: Plugin | `mcpymol --install-plugin` | `mcpymol --install-plugin` |
| 5A: Claude Code | `claude mcp add --scope user mcpymol "$(which mcpymol)"` | wie macOS |
| 5B: Konfigurationsdatei von Claude Desktop | `~/Library/Application Support/Claude/claude_desktop_config.json` | nicht geprüft |

## Fehlerbehebung

| Symptom | Ursache | Lösung |
| --- | --- | --- |
| `mcpymol` wird nicht gefunden | Programmordner fehlt im Suchpfad | `uv tool update-shell` ausführen und die PowerShell neu öffnen |
| Die Zeile «listening on 127.0.0.1:9876» fehlt in PyMOL | Plugin nicht geladen | `mcpymol --install-plugin` erneut ausführen und PyMOL neu starten |
| PyMOL meldet beim Start `SyntaxError: (unicode error)` | Umlaut oder Akzent im Benutzernamen | `mcpymol --uninstall-plugin` ausführen, danach Schritt 4 mit der Zusatzzeile wiederholen |
| PyMOL meldet, dass Python 3.10 oder neuer nötig ist | PyMOL-Version zu alt | PyMOL gemäss Schritt 1 installieren |
| Claude Desktop zeigt `mcpymol` nicht an | Falsche Konfigurationsdatei oder Fehler im JSON | Pfad, Kommas und doppelte Backslashes prüfen, sonst die andere gefundene Datei verwenden |
| Claude erreicht PyMOL nicht | PyMOL läuft nicht oder ohne Plugin | PyMOL starten und die Zeile aus Schritt 4 prüfen |

**Unveröffentlichte Sequenzen:** Die Konservierungsanalyse (`conservation_view`) sendet die Sequenz der Kette an einen öffentlichen Server von ColabFold. Für vertrauliche Proteine ist diese Funktion nicht zu verwenden.

## Aktualisieren und entfernen

Zum Aktualisieren zuerst Claude und PyMOL vollständig beenden, dann ausführen und beide neu starten:

```powershell
uv tool install --force --reinstall --refresh "mcpymol[print] @ https://github.com/ezekwyan/MCPymol/archive/refs/heads/main.zip"
```

Zum Entfernen die Befehle in dieser Reihenfolge ausführen. Die erste Zeile gilt nur für Claude Code; bei Claude Desktop stattdessen den Eintrag `mcpymol` aus der Konfigurationsdatei löschen.

```powershell
claude mcp remove --scope user mcpymol
mcpymol --uninstall-plugin
uv tool uninstall mcpymol
```

Quellen: [MCPymol](https://github.com/ezekwyan/MCPymol), [uv-Installation](https://github.com/astral-sh/uv/blob/main/docs/getting-started/installation.md), [Miniforge](https://github.com/conda-forge/miniforge), [MCP in Claude Code](https://code.claude.com/docs/en/mcp)
