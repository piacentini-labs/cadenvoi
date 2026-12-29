<?php
// Relais de suivi "Pli Volant". Aucune adresse email ni adresse IP n'est enregistrée.
declare(strict_types=1);
$config = require __DIR__ . '/config.php';
$secret = $config['secret'];
$file = __DIR__ . '/evenements.php';       // la première ligne empêche toute lecture par le web
const ENTETE = "<?php exit; ?>\n";

header('X-Robots-Tag: noindex');
header('Cache-Control: no-store, max-age=0');
header('Referrer-Policy: no-referrer');

function param(string $k): string { return isset($_GET[$k]) && is_string($_GET[$k]) ? $_GET[$k] : ''; }
function sign(string $text, string $secret): string { return substr(hash_hmac('sha256', $text, $secret), 0, 32); }
function refuse(int $code, string $text): never { http_response_code($code); header('Content-Type: text/plain; charset=utf-8'); exit($text); }
function save(string $file, array $event): void {
    $h = fopen($file, 'c+b');
    if (!$h) return;
    flock($h, LOCK_EX);
    fseek($h, 0, SEEK_END);
    if (ftell($h) === 0) fwrite($h, ENTETE);
    fwrite($h, json_encode($event, JSON_UNESCAPED_SLASHES) . "\n");
    fflush($h);
    flock($h, LOCK_UN);
    fclose($h);
}
function page(string $title, string $body): never {
    header('Content-Type: text/html; charset=utf-8');
    exit('<!DOCTYPE html><html lang="fr"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        . '<title>' . $title . '</title><body style="font-family:system-ui,Arial,sans-serif;max-width:30rem;margin:15vh auto;padding:0 1rem;color:#222">'
        . '<h1 style="font-size:1.4rem">' . $title . '</h1>' . $body . '</body></html>');
}

$a = param('a'); $m = param('m'); $s = param('s');

if ($a === 'e') {                          // lecture par l'application
    if (!hash_equals(sign('api', $secret), $_SERVER['HTTP_X_RELAY_KEY'] ?? '')) refuse(403, 'Acces refuse');
    $from = max(0, (int) param('from'));
    $events = [];
    $next = $from;
    if (is_file($file)) {
        $h = fopen($file, 'rb');
        flock($h, LOCK_SH);
        if ($from > filesize($file)) $from = 0;
        fseek($h, max($from, strlen(ENTETE)));
        while (count($events) < 2000 && ($line = fgets($h)) !== false) {
            $e = json_decode($line, true);
            if (is_array($e)) $events[] = $e;
        }
        $next = ftell($h);
        flock($h, LOCK_UN);
        fclose($h);
    }
    header('Content-Type: application/json');
    exit(json_encode(['next' => $next, 'events' => $events], JSON_UNESCAPED_SLASHES));
}

if (!preg_match('/^[a-f0-9-]{36}$/', $m)) refuse(404, 'Introuvable');

if ($a === 'o') {
    if (hash_equals(sign("o|$m", $secret), $s)) save($file, ['t' => time(), 'a' => 'o', 'm' => $m]);
    header('Content-Type: image/gif');
    exit(base64_decode('R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7'));
}

if ($a === 'c') {
    $u = param('u');
    // La signature garantit que seuls les liens réellement envoyés sont suivis
    if (!hash_equals(sign("c|$m|$u", $secret), $s)) refuse(403, 'Lien invalide');
    $url = base64_decode(strtr($u, '-_', '+/'));
    if (!$url || !preg_match('#^https?://#i', $url) || preg_match('/[\r\n]/', $url)) refuse(400, 'Lien invalide');
    save($file, ['t' => time(), 'a' => 'c', 'm' => $m, 'u' => $url]);
    header('Location: ' . $url, true, 302);
    exit;
}

if ($a === 'u') {
    if (!hash_equals(sign("u|$m", $secret), $s)) refuse(403, 'Lien invalide');
    if ($_SERVER['REQUEST_METHOD'] === 'POST') {
        save($file, ['t' => time(), 'a' => 'u', 'm' => $m]);
        page('Désinscription enregistrée', '<p>Vous ne recevrez plus ces messages.</p>');
    }
    // Un simple affichage ne désinscrit pas : les antivirus ouvrent les liens automatiquement
    page('Se désinscrire', '<p>Confirmez pour ne plus recevoir ces messages.</p><form method="post">'
        . '<button style="padding:.7rem 1.2rem;font-size:1rem;cursor:pointer">Confirmer la désinscription</button></form>');
}

refuse(404, 'Introuvable');
