from datetime import datetime
from html import escape


def get_races_html(sessions: list) -> str:
    """Generate the race selection page."""

    race_cards = []

    for session in sessions:
        country = escape(str(session.get("country_name") or "Grand Prix"))
        circuit = escape(str(
            session.get("circuit_short_name")
            or session.get("location")
            or "Circuit"
        ))
        session_name = escape(str(session.get("session_name") or "Race"))
        session_key = session.get("session_key")

        # Format the race date for display.
        date_str = session.get("date_start", "")

        try:
            date_formatted = datetime.fromisoformat(
                date_str.replace("Z", "+00:00")
            ).strftime("%b %d, %Y")
        except (ValueError, TypeError):
            date_formatted = "Date unavailable"

        race_cards.append(f"""
        <a href="/dashboard/{session_key}"
           class="block border border-slate-800 rounded-lg bg-[#0d0f12] p-4
                  hover:border-[#E10600]/50 hover:bg-[#111316]
                  transition-colors group">

            <div class="flex items-center justify-between gap-4">

                <div class="min-w-0">

                    <p class="text-[10px] text-slate-500 uppercase tracking-widest mb-2">
                        {date_formatted}
                    </p>

                    <h2 class="text-base font-bold text-slate-200 group-hover:text-white">
                        {country}
                    </h2>

                    <p class="text-xs text-slate-500 mt-1">
                        {circuit}
                    </p>

                </div>

                <div class="flex flex-col items-end gap-2 shrink-0">

                    <span class="text-[10px] text-slate-500 uppercase tracking-wider">
                        {session_name}
                    </span>

                    <span class="text-xs text-white group-hover:text-[#E10600] transition-colors">
                        View Telemetry &rarr;
                    </span>

                </div>

            </div>

        </a>
        """)

    if not race_cards:
        race_cards.append("""
        <div class="border border-slate-800 rounded-lg bg-[#0d0f12] p-8 text-center">
            <p class="text-xs text-slate-500">
                No race data available.
            </p>
        </div>
        """)

    races_html = "\n".join(race_cards)

    return f"""
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">

        <title>F1 Telemetry Dashboard — Race Selection</title>

        <script src="https://cdn.tailwindcss.com"></script>

        <link rel="preconnect" href="https://fonts.googleapis.com">
        <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
        <link href="https://fonts.googleapis.com/css2?family=Chakra+Petch:wght@400;500;600;700&family=Inter:wght@400;500;600;700;800&display=swap" rel="stylesheet">
    </head>

    <body class="bg-[#0C0C0A] text-slate-100 font-['Chakra_Petch'] min-h-screen p-4 md:p-6">

        <div class="max-w-7xl mx-auto">

            <!-- Header -->
            <header class="mb-8 pb-4 border-b border-slate-900">

                <h1 class="text-sm font-bold tracking-wider text-slate-200 uppercase">
                    F1 Telemetry Visualizer
                </h1>

                <p class="text-xs text-slate-600 mt-1">
                    Select a race to explore circuit position and driver telemetry
                </p>

            </header>

            <!-- Race Selection -->
            <main>

                <div class="flex items-center justify-between mb-4">

                    <div>
                        <h2 class="text-xs font-bold text-slate-300 uppercase tracking-wider">
                            Recent Races
                        </h2>

                        <p class="text-[10px] text-slate-500 mt-1">
                            Latest completed Grand Prix sessions
                        </p>
                    </div>

                    <span class="text-[10px] text-slate-500 uppercase tracking-wider">
                        {len(sessions)} Sessions
                    </span>

                </div>

                <section class="grid grid-cols-1 md:grid-cols-2 gap-3">
                    {races_html}
                </section>

            </main>

        </div>

    </body>
    </html>
    """
