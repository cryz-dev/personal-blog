// Liefert die aktuellen Abonnenten-/Follower-Zahlen fuer die Goals-Seite.
//
// YouTube laeuft ueber die offizielle YouTube Data API v3 (kostenlos):
//   1. https://console.cloud.google.com -> Projekt anlegen
//   2. "YouTube Data API v3" aktivieren
//   3. Anmeldedaten -> API-Schluessel erstellen
//   4. Schluessel als YOUTUBE_API_KEY in den Vercel-Projekt-Einstellungen hinterlegen
//
// Instagram hat keine offene API fuer fremde Follower-Zahlen. Wenn ein
// APIFY_TOKEN gesetzt ist, wird die Zahl darueber geholt, sonst bleibt sie 0
// und die Seite faellt auf den gepflegten Wert im HTML zurueck.

const YOUTUBE_HANDLES = {
  opencompany: 'opencompany',
  louismorgner: 'louismorgner',
  cryz: 'cryz_yt',
};

const INSTAGRAM_USERNAME = 'chrislimbergg';

async function fetchYouTube(apiKey, results) {
  const handles = Object.entries(YOUTUBE_HANDLES);

  await Promise.all(handles.map(async ([key, handle]) => {
    const url = 'https://www.googleapis.com/youtube/v3/channels'
      + '?part=statistics'
      + '&forHandle=' + encodeURIComponent('@' + handle)
      + '&key=' + apiKey;

    const response = await fetch(url);
    if (!response.ok) {
      console.error('YouTube API ' + response.status + ' fuer @' + handle);
      return;
    }

    const data = await response.json();
    const channel = data.items && data.items[0];
    if (!channel) {
      console.error('Kein Kanal gefunden fuer @' + handle);
      return;
    }

    if (channel.statistics.hiddenSubscriberCount) {
      console.error('Abonnentenzahl ist versteckt fuer @' + handle);
      return;
    }

    results[key] = parseInt(channel.statistics.subscriberCount, 10) || 0;
  }));
}

async function fetchInstagram(apifyToken, results) {
  const runUrl = 'https://api.apify.com/v2/acts/apify~instagram-followers-count-scraper'
    + '/run-sync-get-dataset-items?token=' + apifyToken + '&timeout=30';

  const response = await fetch(runUrl, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ usernames: [INSTAGRAM_USERNAME] }),
  });

  const data = await response.json();
  if (Array.isArray(data) && data.length > 0 && data[0].followersCount) {
    results.instagram = data[0].followersCount;
  }
}

export default async function handler(req, res) {
  res.setHeader('Access-Control-Allow-Origin', '*');
  res.setHeader('Cache-Control', 's-maxage=3600, stale-while-revalidate=1800');

  const results = {
    opencompany: 0,
    louismorgner: 0,
    cryz: 0,
    instagram: 0,
  };

  const youtubeKey = process.env.YOUTUBE_API_KEY;
  const apifyToken = process.env.APIFY_TOKEN;

  if (youtubeKey) {
    try {
      await fetchYouTube(youtubeKey, results);
    } catch (e) {
      console.error('YouTube fetch fehlgeschlagen:', e.message);
    }
  }

  if (apifyToken) {
    try {
      await fetchInstagram(apifyToken, results);
    } catch (e) {
      console.error('Instagram fetch fehlgeschlagen:', e.message);
    }
  }

  return res.status(200).json(results);
}
