"""
Bibliothèque de modèles d'emails sectoriels prédéfinis.
"""

TEMPLATES = [
    {
        "id": "prospection-b2b",
        "category": "Commercial",
        "emoji": "💼",
        "name": "Prospection B2B",
        "description": "Premier contact professionnel avec un prospect",
        "subject": "Une solution pour {entreprise} — {prénom}",
        "body_text": """Bonjour {prénom},

Je me permets de vous contacter car j'ai remarqué que {entreprise} pourrait bénéficier de notre solution.

Nous aidons des entreprises comme la vôtre à [bénéfice clé], ce qui leur permet de [résultat concret].

Seriez-vous disponible pour un échange de 15 minutes cette semaine ?

Bien cordialement,
[Votre prénom]
[Votre société]
[Votre téléphone]""",
        "body_html": """<div style="font-family:Arial,sans-serif;max-width:600px;margin:0 auto;color:#333">
  <p>Bonjour <strong>{prénom}</strong>,</p>
  <p>Je me permets de vous contacter car j'ai remarqué que <strong>{entreprise}</strong> pourrait bénéficier de notre solution.</p>
  <p>Nous aidons des entreprises comme la vôtre à <strong>[bénéfice clé]</strong>, ce qui leur permet de <strong>[résultat concret]</strong>.</p>
  <p>Seriez-vous disponible pour un échange de 15 minutes cette semaine ?</p>
  <br>
  <p>Bien cordialement,<br><strong>[Votre prénom]</strong><br>[Votre société]<br>[Votre téléphone]</p>
</div>"""
    },
    {
        "id": "relance-commerciale",
        "category": "Commercial",
        "emoji": "🔁",
        "name": "Relance commerciale",
        "description": "Relance après un premier contact sans réponse",
        "subject": "Suite à notre échange sur {produit} — {prénom}",
        "body_text": """Bonjour {prénom},

Lors de notre échange du {dernier_contact}, nous avions évoqué {produit} pour {entreprise}.

Je me permets de revenir vers vous afin de connaître l'avancement de votre réflexion.

Avez-vous des questions auxquelles je pourrais répondre ?

Bien cordialement,
[Votre prénom]""",
        "body_html": """<div style="font-family:Arial,sans-serif;max-width:600px;margin:0 auto;color:#333">
  <p>Bonjour <strong>{prénom}</strong>,</p>
  <p>Lors de notre échange du <strong>{dernier_contact}</strong>, nous avions évoqué <strong>{produit}</strong> pour <strong>{entreprise}</strong>.</p>
  <p>Je me permets de revenir vers vous afin de connaître l'avancement de votre réflexion.</p>
  <p>Avez-vous des questions auxquelles je pourrais répondre ?</p>
  <br>
  <p>Bien cordialement,<br><strong>[Votre prénom]</strong></p>
</div>"""
    },
    {
        "id": "immobilier-propriétaire",
        "category": "Immobilier",
        "emoji": "🏠",
        "name": "Contact propriétaire",
        "description": "Prise de contact avec un propriétaire vendeur",
        "subject": "Votre bien au {adresse} — une offre sérieuse ?",
        "body_text": """Bonjour {prénom},

J'ai vu que votre bien situé au {adresse} est disponible.

En tant que [agent/investisseur], je suis activement à la recherche de biens dans ce secteur et votre propriété correspond parfaitement à mes critères.

Seriez-vous disponible pour en discuter ?

Cordialement,
[Votre prénom]""",
        "body_html": """<div style="font-family:Arial,sans-serif;max-width:600px;margin:0 auto;color:#333">
  <p>Bonjour <strong>{prénom}</strong>,</p>
  <p>J'ai vu que votre bien situé au <strong>{adresse}</strong> est disponible.</p>
  <p>En tant que [agent/investisseur], je suis activement à la recherche de biens dans ce secteur et votre propriété correspond parfaitement à mes critères.</p>
  <p>Seriez-vous disponible pour en discuter ?</p>
  <br>
  <p>Cordialement,<br><strong>[Votre prénom]</strong></p>
</div>"""
    },
    {
        "id": "suivi-client",
        "category": "Service client",
        "emoji": "🤝",
        "name": "Suivi client",
        "description": "Message de suivi après une vente ou prestation",
        "subject": "Comment se passe votre expérience avec {produit} ?",
        "body_text": """Bonjour {prénom},

Cela fait maintenant {durée} que vous utilisez {produit} et je voulais prendre de vos nouvelles.

Êtes-vous satisfait(e) ? Y a-t-il quelque chose que nous pourrions améliorer ?

Votre avis nous est précieux.

À votre disposition,
[Votre prénom]
[Service client]""",
        "body_html": """<div style="font-family:Arial,sans-serif;max-width:600px;margin:0 auto;color:#333">
  <p>Bonjour <strong>{prénom}</strong>,</p>
  <p>Cela fait maintenant <strong>{durée}</strong> que vous utilisez <strong>{produit}</strong> et je voulais prendre de vos nouvelles.</p>
  <p>Êtes-vous satisfait(e) ? Y a-t-il quelque chose que nous pourrions améliorer ?</p>
  <p>Votre avis nous est précieux.</p>
  <br>
  <p>À votre disposition,<br><strong>[Votre prénom]</strong><br>[Service client]</p>
</div>"""
    },
    {
        "id": "newsletter",
        "category": "Marketing",
        "emoji": "📰",
        "name": "Newsletter",
        "description": "Newsletter mensuelle ou hebdomadaire",
        "subject": "📩 Les actus de [Votre société] — {mois}",
        "body_text": """Bonjour {prénom},

Voici les dernières nouvelles de [Votre société] pour {mois}.

🔸 [Actualité 1]
🔸 [Actualité 2]
🔸 [Actualité 3]

Pour en savoir plus : [lien]

À bientôt,
L'équipe [Votre société]

---
Pour ne plus recevoir ces emails, répondez "STOP".""",
        "body_html": """<div style="font-family:Arial,sans-serif;max-width:600px;margin:0 auto;color:#333;background:#f9f9f9;padding:20px;border-radius:8px">
  <div style="background:#fff;padding:24px;border-radius:6px;border:1px solid #eee">
    <h2 style="color:#1a1a2e;margin-bottom:16px">Bonjour {prénom} 👋</h2>
    <p>Voici les dernières nouvelles de <strong>[Votre société]</strong> pour <strong>{mois}</strong>.</p>
    <ul style="padding-left:20px;line-height:2">
      <li><strong>[Actualité 1]</strong></li>
      <li><strong>[Actualité 2]</strong></li>
      <li><strong>[Actualité 3]</strong></li>
    </ul>
    <p><a href="[lien]" style="color:#5b8def">Pour en savoir plus →</a></p>
    <hr style="border:none;border-top:1px solid #eee;margin:20px 0">
    <p style="font-size:12px;color:#999">Pour ne plus recevoir ces emails, répondez "STOP".</p>
  </div>
</div>"""
    },
    {
        "id": "evenement-invitation",
        "category": "Événementiel",
        "emoji": "🎟️",
        "name": "Invitation événement",
        "description": "Invitation à un webinaire, conférence ou événement",
        "subject": "🎟️ {prénom}, vous êtes invité(e) à [Nom événement]",
        "body_text": """Bonjour {prénom},

Nous avons le plaisir de vous inviter à [Nom événement].

📅 Date : {date_evenement}
📍 Lieu : {lieu}
⏰ Heure : {heure}

Au programme : [Programme]

Pour confirmer votre présence : [lien d'inscription]

Nous espérons vous y voir !

L'équipe [Votre société]""",
        "body_html": """<div style="font-family:Arial,sans-serif;max-width:600px;margin:0 auto;color:#333">
  <div style="background:linear-gradient(135deg,#5b8def,#a855f7);padding:24px;border-radius:8px 8px 0 0;text-align:center">
    <h1 style="color:#fff;margin:0;font-size:22px">[Nom événement]</h1>
    <p style="color:rgba(255,255,255,0.85);margin:8px 0 0">Vous êtes invité(e)</p>
  </div>
  <div style="background:#fff;padding:24px;border-radius:0 0 8px 8px;border:1px solid #eee">
    <p>Bonjour <strong>{prénom}</strong>,</p>
    <p>Nous avons le plaisir de vous inviter à <strong>[Nom événement]</strong>.</p>
    <table style="width:100%;border-collapse:collapse;margin:16px 0">
      <tr><td style="padding:8px;color:#666">📅 Date</td><td style="padding:8px;font-weight:600">{date_evenement}</td></tr>
      <tr style="background:#f9f9f9"><td style="padding:8px;color:#666">📍 Lieu</td><td style="padding:8px;font-weight:600">{lieu}</td></tr>
      <tr><td style="padding:8px;color:#666">⏰ Heure</td><td style="padding:8px;font-weight:600">{heure}</td></tr>
    </table>
    <div style="text-align:center;margin:24px 0">
      <a href="[lien d'inscription]" style="background:linear-gradient(135deg,#5b8def,#a855f7);color:#fff;padding:12px 28px;border-radius:6px;text-decoration:none;font-weight:600;display:inline-block">Je m'inscris →</a>
    </div>
  </div>
</div>"""
    },
    {
        "id": "recrutement",
        "category": "RH",
        "emoji": "👤",
        "name": "Recrutement",
        "description": "Prise de contact avec un candidat potentiel",
        "subject": "Opportunité chez [Votre société] — {poste}",
        "body_text": """Bonjour {prénom},

Votre profil de {poste} a retenu toute notre attention.

[Votre société] est à la recherche d'un(e) {poste} pour rejoindre notre équipe.

Nous proposons : [avantages]

Seriez-vous ouvert(e) à en discuter ?

Bien cordialement,
[Votre prénom]
[Poste] — [Votre société]""",
        "body_html": """<div style="font-family:Arial,sans-serif;max-width:600px;margin:0 auto;color:#333">
  <p>Bonjour <strong>{prénom}</strong>,</p>
  <p>Votre profil de <strong>{poste}</strong> a retenu toute notre attention.</p>
  <p><strong>[Votre société]</strong> est à la recherche d'un(e) {poste} pour rejoindre notre équipe.</p>
  <p>Nous proposons : <strong>[avantages]</strong></p>
  <p>Seriez-vous ouvert(e) à en discuter ?</p>
  <br>
  <p>Bien cordialement,<br><strong>[Votre prénom]</strong><br>[Poste] — [Votre société]</p>
</div>"""
    },
    {
        "id": "remerciement",
        "category": "Relation client",
        "emoji": "🙏",
        "name": "Remerciement",
        "description": "Email de remerciement après un achat ou rendez-vous",
        "subject": "Merci {prénom} — [Votre société]",
        "body_text": """Bonjour {prénom},

Je tenais à vous remercier pour {motif}.

C'est un plaisir de travailler avec vous et {entreprise}.

N'hésitez pas à me contacter si vous avez des questions.

Très cordialement,
[Votre prénom]
[Votre société]""",
        "body_html": """<div style="font-family:Arial,sans-serif;max-width:600px;margin:0 auto;color:#333">
  <p>Bonjour <strong>{prénom}</strong>,</p>
  <p>Je tenais à vous remercier pour <strong>{motif}</strong>.</p>
  <p>C'est un plaisir de travailler avec vous et <strong>{entreprise}</strong>.</p>
  <p>N'hésitez pas à me contacter si vous avez des questions.</p>
  <br>
  <p>Très cordialement,<br><strong>[Votre prénom]</strong><br>[Votre société]</p>
</div>"""
    },
]


def get_all() -> list:
    return TEMPLATES


def get_by_id(template_id: str) -> dict | None:
    for t in TEMPLATES:
        if t["id"] == template_id:
            return t
    return None


def get_categories() -> list:
    seen = set()
    cats = []
    for t in TEMPLATES:
        if t["category"] not in seen:
            cats.append(t["category"])
            seen.add(t["category"])
    return cats
