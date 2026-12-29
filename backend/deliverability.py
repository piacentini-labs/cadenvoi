"""
Analyse de délivrabilité des emails avant envoi.
Détecte les mots spam, vérifie la structure de l'email,
donne des conseils SPF/DKIM.
"""
import re

# Mots et expressions déclencheurs de filtres anti-spam
SPAM_WORDS = [
    # Offres trop alléchantes
    "gratuit", "gratis", "free", "cadeau", "offre spéciale", "offre limitée",
    "prix incroyable", "incroyable", "urgent", "agissez maintenant", "act now",
    "limited time", "don't delete", "ne supprimez pas",
    # Financier
    "gagner de l'argent", "make money", "cash", "revenu supplémentaire",
    "enrichissez-vous", "devenir riche", "get rich", "million", "milliard",
    "prêt", "crédit", "remboursement", "cashback", "casino", "jackpot",
    # Médical / santé
    "perdre du poids", "perte de poids", "amaigrissement", "régime miracle",
    "viagra", "cialis", "médicament", "remède miracle",
    # Spam classique
    "cliquez ici", "click here", "unsubscribe", "désabonner",
    "100%", "garanti", "garantie", "certifié",
    "!!!",  # répétition de ponctuation
    # Marketing agressif
    "achetez maintenant", "buy now", "commander maintenant", "order now",
    "promotion exclusive", "offre exclusive", "vente flash",
]

# Patterns regex (liste noire)
SPAM_PATTERNS = [
    (r'\$+\d', "Symboles monétaires répétés"),
    (r'!{2,}', "Points d'exclamation répétés"),
    (r'\?{2,}', "Points d'interrogation répétés"),
    (r'[A-ZÀÂÉÈÊËÎÏÔÙÛÜÇ]{5,}', "Texte en majuscules"),
    (r'https?://bit\.ly|tinyurl|goo\.gl|t\.co', "URL raccourcie (suspect)"),
]

# Poids par catégorie
SPAM_WORD_SCORE = 8      # points par mot spam
PATTERN_SCORE   = 5      # points par pattern
MAX_SCORE       = 100
GOOD_THRESHOLD  = 70
MED_THRESHOLD   = 40


def analyze(subject: str, body_text: str, body_html: str = "", sender_email: str = "") -> dict:
    """
    Analyse et retourne un score de délivrabilité (0-100, plus haut = mieux).
    """
    issues = []
    warnings = []
    ok_points = []
    score = 100

    content = (subject + " " + body_text + " " + body_html).lower()

    # 1. Mots spam
    found_spam = []
    for word in SPAM_WORDS:
        if word.lower() in content:
            found_spam.append(word)
    if found_spam:
        deduction = min(len(found_spam) * SPAM_WORD_SCORE, 40)
        score -= deduction
        for w in found_spam[:5]:  # max 5 affichés
            issues.append(f"Mot spam détecté : « {w} »")
        if len(found_spam) > 5:
            issues.append(f"…et {len(found_spam) - 5} autre(s) mot(s) suspects")

    # 2. Patterns regex
    for pattern, desc in SPAM_PATTERNS:
        if re.search(pattern, subject + " " + body_text, re.UNICODE):
            score -= PATTERN_SCORE
            warnings.append(desc)

    # 3. Objet trop court ou trop long
    subj_len = len(subject.strip())
    if subj_len < 5:
        issues.append("Objet trop court (< 5 caractères)")
        score -= 10
    elif subj_len > 80:
        warnings.append(f"Objet long ({subj_len} car.) — peut être tronqué dans certains clients")
        score -= 5
    else:
        ok_points.append(f"Objet de longueur correcte ({subj_len} caractères)")

    # 4. Corps vide
    if not body_text.strip() and not body_html.strip():
        issues.append("Corps du message vide")
        score -= 20
    else:
        ok_points.append("Corps du message présent")

    # 5. Ratio texte/HTML (si HTML)
    if body_html and len(body_html) > 0:
        text_len = len(re.sub(r'<[^>]+>', '', body_html))
        if text_len < 50:
            warnings.append("Trop peu de texte visible dans le HTML")
            score -= 8
        else:
            ok_points.append("Ratio texte/HTML correct")

    # 6. Présence de variables (personnalisation)
    if re.search(r'\{[^}]+\}', subject + body_text):
        ok_points.append("Email personnalisé avec variables ✓")
    else:
        warnings.append("Aucune variable de personnalisation détectée")
        score -= 5

    # 7. Objet avec majuscules excessives
    caps_ratio = sum(1 for c in subject if c.isupper()) / max(len(subject), 1)
    if caps_ratio > 0.5 and len(subject) > 4:
        warnings.append("Trop de majuscules dans l'objet")
        score -= 8
    elif subject == subject.lower() and len(subject) > 3:
        ok_points.append("Capitalisation naturelle de l'objet")

    # 8. Longueur corps
    body_len = len(body_text.strip())
    if body_len > 0 and body_len < 50:
        warnings.append("Corps du message très court")
        score -= 5
    elif body_len > 50:
        ok_points.append("Contenu suffisant")

    # 9. Conseils infrastructure (informatifs uniquement)
    infra_hints = [
        {
            "type": "info",
            "title": "SPF (Sender Policy Framework)",
            "detail": "Vérifiez que l'enregistrement SPF de votre domaine autorise votre serveur SMTP. Testez sur mxtoolbox.com/spf."
        },
        {
            "type": "info",
            "title": "DKIM (DomainKeys Identified Mail)",
            "detail": "Activez DKIM sur votre serveur pour signer les emails sortants. Consultez votre hébergeur ou provider SMTP."
        },
        {
            "type": "info",
            "title": "DMARC",
            "detail": "Ajoutez un enregistrement DMARC pour protéger votre domaine contre l'usurpation."
        },
    ]

    score = max(0, min(100, score))

    if score >= GOOD_THRESHOLD:
        level = "good"
        label = "Bonne délivrabilité"
    elif score >= MED_THRESHOLD:
        level = "medium"
        label = "Délivrabilité moyenne"
    else:
        level = "low"
        label = "Risque de spam élevé"

    return {
        "score":       score,
        "level":       level,
        "label":       label,
        "issues":      issues,
        "warnings":    warnings,
        "ok_points":   ok_points,
        "infra_hints": infra_hints,
        "spam_words":  found_spam[:10],
    }
