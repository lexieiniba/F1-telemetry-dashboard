def get_dashboard_html(session_key: int) -> str:
    return f"""
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">

        <title>F1 Telemetry Dashboard — Session {session_key}</title>

        <script src="https://cdn.tailwindcss.com"></script>

        <link rel="preconnect" href="https://fonts.googleapis.com">
        <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
        <link href="https://fonts.googleapis.com/css2?family=Chakra+Petch:wght@400;500;600;700&family=Inter:wght@400;500;600;700;800&display=swap" rel="stylesheet">
    </head>

    <body class="bg-[#0C0C0A] text-slate-100 font-['Chakra_Petch'] min-h-screen p-4 md:p-6">

        <div class="max-w-7xl mx-auto">

            <!-- Header -->
            <header class="mb-5 pb-4 border-b border-slate-900 flex justify-between items-baseline">

                <div>
                    <h1 class="text-sm font-bold tracking-wider text-slate-200 uppercase">
                        Circuit Geometry & Telemetry Visualizer
                    </h1>

                    <p class="text-xs text-slate-600 mt-1">
                        Session Key: {session_key}
                    </p>
                </div>

                <a
                    href="/"
                    class="text-xs text-white hover:underline"
                >
                    &larr; Back to Sessions
                </a>

            </header>

            <!-- Session Information Bar -->
            <section class="mb-4 border border-slate-800 rounded-lg bg-[#0d0f12] px-4 py-3">

                <div class="grid grid-cols-1 md:grid-cols-4 gap-4">

                    <!-- Grand Prix -->
                    <div>
                        <p class="text-[10px] text-slate-500 uppercase tracking-widest mb-1">
                            Grand Prix
                        </p>
                        <p id="sessionGrandPrix" class="text-sm font-bold text-slate-200">
                            Loading...
                        </p>
                    </div>

                    <!-- Session Type -->
                    <div>
                        <p class="text-[10px] text-slate-500 uppercase tracking-widest mb-1">
                            Session
                        </p>
                        <p id="sessionType" class="text-sm font-bold text-slate-200">
                            Loading...
                        </p>
                    </div>

                    <!-- Circuit -->
                    <div>
                        <p class="text-[10px] text-slate-500 uppercase tracking-widest mb-1">
                            Circuit
                        </p>
                        <p id="sessionCircuit" class="text-sm font-bold text-slate-200">
                            Loading...
                        </p>
                    </div>

                    <!-- Date -->
                    <div>
                        <p class="text-[10px] text-slate-500 uppercase tracking-widest mb-1">
                            Date
                        </p>
                        <p id="sessionDate" class="text-sm font-bold text-slate-200">
                            Loading...
                        </p>
                    </div>

                </div>

            </section>


            <!-- Main Workspace -->
            <div class="grid grid-cols-1 lg:grid-cols-3 gap-4 items-stretch">


                <!-- LEFT: Driver Leaderboard -->
                <aside id="leaderboardPanel" class="lg:col-span-1 min-w-0 border border-slate-800 rounded-lg bg-[#0d0f12] p-3">

                    <div class="flex items-center justify-between mb-3 pb-2 border-b border-slate-800">

                        <h2 class="text-xs font-bold text-slate-300 uppercase tracking-wider">
                            Driver Standings
                        </h2>

                        <span class="text-[10px] text-slate-500 uppercase tracking-wider">
                            Session
                        </span>

                    </div>

                    <ul
                        id="driverList"
                        class="space-y-1 text-xs"
                    ></ul>

                </aside>


                <!-- RIGHT: Circuit and Driver Information -->
                <div id="rightColumn" class="lg:col-span-2 min-w-0 flex flex-col gap-4">


                    <!-- Circuit Panel -->
                    <main class="min-w-0 shrink-0 border border-slate-800 rounded-lg bg-[#0d0f12] p-3 md:p-4">

                        <div class="flex items-center justify-between mb-3">

                            <h2 class="text-xs font-bold text-slate-300 uppercase tracking-wider">
                                Circuit Map
                            </h2>

                            <span class="text-[10px] font-mono text-slate-500">
                                SESSION POSITION DATA
                            </span>

                        </div>


                        <!-- Circuit Canvas -->
                        <div class="relative w-full flex justify-center">

                            <canvas
                                id="trackCanvas"
                                width="700"
                                height="600"
                                class="rounded border border-slate-800 max-w-full h-auto"
                            ></canvas>

                        </div>


                        <!-- Playback Controls -->
                        <div class="w-full mt-4 flex items-center gap-3 text-xs text-slate-400">

                            <button
                                id="playBtn"
                                class="w-16 h-8 rounded-md bg-[#E10600]/40 text-white font-bold tracking-wide hover:bg-[#b80500] transition-colors"
                            >
                                Play
                            </button>

                            <span
                                id="timeLabel"
                                class="w-14 text-center tabular-nums text-slate-300"
                            >
                                0:00
                            </span>

                            <input
                                id="timeSlider"
                                type="range"
                                min="0"
                                max="120"
                                step="0.5"
                                value="0"
                                class="flex-1 min-w-[100px] accent-[#E10600] cursor-pointer"
                            >

                            <select
                                id="speedSelect"
                                class="h-8 bg-[#17191d] border border-slate-700 rounded-md px-3 text-slate-200 outline-none focus:border-[#E10600]/40 transition-colors"
                            >
                                <option value="0.5">0.5x</option>
                                <option value="1">1x</option>
                                <option value="5" selected>5x</option>
                                <option value="20">20x</option>
                                <option value="60">60x</option>
                            </select>

                        </div>


                        <!-- Playback Status -->
                        <p
                            id="statusMsg"
                            class="w-full mt-2 text-xs font-mono text-slate-600 h-4"
                        ></p>

                    </main>


                    <!-- Selected Driver Telemetry Panel -->
                    <section id="telemetryPanel" class="min-w-0 flex-1 min-h-[400px] border border-slate-800 rounded-lg bg-slate-900/30 p-4">
                        <div class="flex items-center justify-between mb-2 pb-1 border-b border-slate-800">

                            <h2 class="text-xs font-bold text-slate-300 uppercase tracking-wider">
                                Driver Telemetry
                            </h2>

                            <span class="text-[10px] text-slate-500 uppercase tracking-wider">
                                Selected Driver
                            </span>

                        </div>


                        <div
                            id="telemetryStats"
                            class="space-y-3 text-xs text-slate-300"
                        >

                            <p class="text-slate-600">
                                Select a driver to view their session telemetry.
                            </p>

                        </div>

                    </section>

                </div>

            </div>

        </div>

        <!-- Canvas initialization -->
        <script>
            const canvas = document.getElementById('trackCanvas');
            const ctx = canvas.getContext('2d');
        </script>

        <!-- Driver and Telemetry Logic -->
        <script src="/static/drivers.js"></script>

    </body>
    </html>
    """