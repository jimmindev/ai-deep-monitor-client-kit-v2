# Mettre à jour les trois kits depuis le terminal

[Client Kit V2 · v2.0.16](https://github.com/jimmindev/ai-deep-monitor-client-kit-v2/blob/main/docs/installation-v2.md) · [Claude–Ollama · v1.2.0-dev.18](https://github.com/jimmindev/ai-deep-monitor-client-kit-v2/blob/main/docs/installation-claude.md) · [Simulateur APC · v1.2.4](https://github.com/jimmindev/ai-deep-monitor-client-kit-v2/blob/main/docs/installation-apc.md)

Sur la machine du kit, utilisez le compte qui a fait l’installation. Depuis un Mac connecté en SSH à Ubuntu, utilisez le bloc Linux dans la session SSH. Chaque kit se met à jour séparément. Attendez la fin de toute opération lancée depuis le panneau web. La clé GHCR en lecture déjà configurée est réutilisée.

## Client Kit V2

Dans la maintenance web de la V2, recherchez la mise à jour et confirmez-la. Vérifiez ensuite la version du compte et ouvrez **Sources de l’assistant → Bibliothèque documentaire**. Pour le terminal, utilisez les commandes ci-dessous.

Démarrez Docker. Le script actualise les outils et vérifie les images signées. Prévoyez une interruption pendant la sauvegarde et le redémarrage. Vérifiez la version dans le menu du compte après reconnexion.

### Linux, Raspberry Pi OS et Jetson

Si le menu a installé la V2 dans l’ancien dossier, remplacez uniquement la première ligne par `kit="$HOME/ai-deep-monitor"`. Gardez le contrôle de l’image pour protéger la V1.

~~~bash
kit="$HOME/ai-deep-monitor-v2"
if grep -q 'ai-deep-monitor-v2-api:' "$kit/docker-compose.release.yml"; then
  bash "$kit/ai-deep-monitor.sh" --install-dir "$kit" update &&
  bash "$kit/ai-deep-monitor.sh" --install-dir "$kit" status
else
  echo "V2 introuvable dans $kit. Aucune mise à jour lancée."
fi
~~~

### Windows PowerShell

~~~powershell
$kit = 'C:\ai-deep-monitor-v2'
if (Select-String -LiteralPath "$kit\docker-compose.release.yml" -SimpleMatch 'ai-deep-monitor-v2-api:' -Quiet -ErrorAction Stop) {
    powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$kit\ai-deep-monitor.ps1" -InstallDir $kit -Command update
    if ($LASTEXITCODE -eq 0) {
        powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$kit\ai-deep-monitor.ps1" -InstallDir $kit -Command status
    }
} else {
    Write-Warning "V2 introuvable. Aucune mise à jour lancée."
}
~~~

### Depuis un Mac

Le Client Kit V2 cible Windows et Linux. Pour une V2 hébergée dans une VM Linux sur Mac, ouvrez le terminal de la VM et utilisez le bloc Linux. Vous pouvez aussi lancer la mise à jour dans la maintenance web de la V2.

## Claude–Ollama

Ouvrez le panneau HTTPS du kit sur le port 8088. Dans **Mises à jour**, vérifiez la version et confirmez le redémarrage. Pour les images, installez un modèle local compatible vision tel que qwen3.5:9b. Dans **Connexion à Deep Monitor**, générez le code HTTPS puis collez-le dans **Assistant IA → Réglages → Claude Code** de la V2. Le port 8443 sert à cette API. Le jeton de lecture du datacenter est distinct.

Ces commandes concernent le service installé par le lanceur GHCR. Sous Windows, le lanceur installe Python 3.12. Si cette version manque, contrôlez les versions avec **py -0**. Si Python 3.10 ou plus récent est disponible, remplacez **py -3.12** par **py -3**. Vérifiez que le service Ollama est actif. La commande `info` peut afficher des identifiants ou un code de maintenance. Gardez cette sortie privée.

**1. Demander la mise à jour depuis n’importe quel dossier**

Linux et macOS, dans Terminal

~~~bash
kit="$HOME/.config/AI-Deep-Monitor/Claude-Ollama-Kit"
python3 "$kit/kit_service.py" update
~~~

Windows PowerShell

~~~powershell
$kit = "$env:LOCALAPPDATA\AI-Deep-Monitor\Claude-Ollama-Kit"
py -3.12 "$kit\kit_service.py" update
~~~

**2. Vérifier le résultat**

« Demande enregistrée » signifie que le service doit encore traiter la demande. Attendez le redémarrage puis vérifiez la version dans **Mises à jour** ou exécutez le bloc correspondant. Si la version reste inchangée, vérifiez le journal, le service et la disponibilité d’une version plus récente.

Linux et macOS

~~~bash
kit="$HOME/.config/AI-Deep-Monitor/Claude-Ollama-Kit"
python3 "$kit/kit_service.py" info
tail -n 20 "$kit/service.log"
~~~

Windows PowerShell

~~~powershell
$kit = "$env:LOCALAPPDATA\AI-Deep-Monitor\Claude-Ollama-Kit"
py -3.12 "$kit\kit_service.py" info
Get-Content -LiteralPath "$kit\service.log" -Tail 20
~~~

**3. Revenir en arrière si nécessaire**

Si une version précédente existe, reprenez le premier bloc de votre système et remplacez `update` par `rollback`. Attendez le redémarrage et répétez le contrôle. Si `kit_service.py` est absent, vérifiez le compte et le chemin, puis relancez le lanceur officiel pour installer le service. Conservez les données.

## Simulateur APC

Ouvrez l’adresse du panneau indiquée par le lanceur (port 8086 par défaut) sur un réseau de confiance. Dans **Mises à jour**, utilisez le code de maintenance et confirmez la mise à jour. Vérifiez ensuite les appareils virtuels et leurs ports. Cette opération est indépendante de la V2 et de Claude.

Ces commandes concernent le service installé par le lanceur GHCR. Sous Windows, le lanceur installe Python 3.12. Si cette version manque, contrôlez les versions avec **py -0**. Si Python 3.10 ou plus récent est disponible, remplacez **py -3.12** par **py -3**. Démarrez Docker. La commande `info` peut afficher des identifiants ou un code de maintenance. Gardez cette sortie privée.

**1. Demander la mise à jour depuis n’importe quel dossier**

Linux et macOS, dans Terminal

~~~bash
kit="$HOME/.config/AI-Deep-Monitor/APC-Kit"
python3 "$kit/kit_service.py" update
~~~

Windows PowerShell

~~~powershell
$kit = "$env:LOCALAPPDATA\AI-Deep-Monitor\APC-Kit"
py -3.12 "$kit\kit_service.py" update
~~~

**2. Vérifier le résultat**

« Demande enregistrée » signifie que le service doit encore traiter la demande. Attendez le redémarrage puis vérifiez la version dans **Mises à jour** ou exécutez le bloc correspondant. Si la version reste inchangée, vérifiez le journal, le service et la disponibilité d’une version plus récente.

Linux et macOS

~~~bash
kit="$HOME/.config/AI-Deep-Monitor/APC-Kit"
python3 "$kit/kit_service.py" info
tail -n 20 "$kit/service.log"
~~~

Windows PowerShell

~~~powershell
$kit = "$env:LOCALAPPDATA\AI-Deep-Monitor\APC-Kit"
py -3.12 "$kit\kit_service.py" info
Get-Content -LiteralPath "$kit\service.log" -Tail 20
~~~

**3. Revenir en arrière si nécessaire**

Si une version précédente existe, reprenez le premier bloc de votre système et remplacez `update` par `rollback`. Attendez le redémarrage et répétez le contrôle. Si `kit_service.py` est absent, vérifiez le compte et le chemin, puis relancez le lanceur officiel pour installer le service. Conservez les données.

## Recherche documentaire

Sauvegardez la V2. Mettez à jour le kit Claude vers v1.2.0-dev.18 puis la V2 vers v2.0.16. La migration 75 permet l’indexation automatique des fiches actives. Le kit reçoit le texte des documents pour produire les vecteurs. Vérifiez les autorisations avant la connexion. [Préparer Ollama et tester la recherche multilingue](import-documents-ollama.md).
