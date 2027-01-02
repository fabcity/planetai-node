"""The Indonesian for the node's own reading (reading.rules): each English sentence and the one that says it.

A slot in braces keeps its name in both. tests/test_written.py fails on a sentence with no Indonesian."""

ID = {
    # --- section headings and the empty section
    "The region it belongs to": "Wilayah tempat ini berada",
    "What the land allows": "Apa yang dimungkinkan oleh lahannya",
    "What people here need": "Apa yang dibutuhkan warga di sini",
    "How the place behaves": "Bagaimana tempat ini berubah",
    "The life of the street": "Kehidupan jalanan",
    "The node holds nothing yet that speaks to this.": "Node belum menyimpan apa pun tentang hal ini.",

    # --- distances and the public map
    "within a kilometre": "dalam jarak satu kilometer",
    "about {km} km away": "sekitar {km} km dari sini",
    "within {km} km": "dalam jarak {km} km",
    "{sentence}, as far as the public map goes.": "{sentence}, sejauh yang tercatat di peta umum.",
    "the lab {near}": "lab {near}",

    # --- the region
    " that ends in {end}": " yang bermuara di {end}",
    "the sea": "laut",
    "a closed basin": "cekungan tertutup",
    "Rain that falls here leaves by a basin of {area} km²{ends}, inside a bioregion of {region} km².":
        "Hujan yang jatuh di sini mengalir lewat daerah aliran seluas {area} km²{ends}, di dalam bioregion seluas {region} km².",
    "Walk the water from here to the sea, and mark what enters it": "Susuri air dari sini sampai ke laut, dan tandai apa saja yang masuk ke dalamnya",
    "Walk the water downstream, and mark what enters it": "Susuri air ke hilir, dan tandai apa saja yang masuk ke dalamnya",
    "This place drains through a basin of {area} km²{ends}. What leaves the ground here goes down it.":
        "Air dari tempat ini mengalir lewat daerah aliran seluas {area} km²{ends}. Apa pun yang terbawa dari tanah di sini ikut turun ke sana.",
    "Follow the nearest river downstream for a morning with the neighbours, and photograph every drain and outfall on the way.":
        "Susuri sungai terdekat ke hilir selama satu pagi bersama tetangga, dan foto setiap selokan dan saluran buangan di sepanjang jalan.",
    "A river runs within a kilometre.": "Ada sungai dalam jarak satu kilometer.",
    "The nearest river is about {km} km away.": "Sungai terdekat sekitar {km} km dari sini.",
    "Between {low}% and {high}%": "Antara {low}% dan {high}%",
    "{span} of the electricity here is made by burning fuel, on the {grid} grid.":
        "{span} listrik di sini dibuat dengan membakar bahan bakar, di jaringan {grid}.",
    "Count the roofs that could carry panels, then share one array among neighbours":
        "Hitung atap yang bisa dipasangi panel surya, lalu pakai satu rangkaian bersama tetangga",
    "At least {share}% of the power on the {grid} grid is made by burning fuel.":
        "Sedikitnya {share}% listrik di jaringan {grid} dibuat dengan membakar bahan bakar.",
    "List ten roofs on the street that face the sun, and ask who would share the cost of one array.":
        "Catat sepuluh atap di jalan ini yang terkena matahari, dan tanyakan siapa yang mau ikut menanggung biaya satu rangkaian.",
    "{place} is on the Fab City Index as {label}, with {measured} of {cells} cells measured.":
        "{place} tercatat di Fab City Index sebagai {label}, dengan {measured} dari {cells} sel sudah diukur.",
    "{measured} of the {cells} cells of {place} on the Fab City Index is measured. A node that measures here can fill another.":
        "{measured} dari {cells} sel {place} di Fab City Index sudah diukur. Node yang mengukur di sini bisa mengisi satu lagi.",
    "{measured} of the {cells} cells of {place} on the Fab City Index are measured. A node that measures here can fill another.":
        "{measured} dari {cells} sel {place} di Fab City Index sudah diukur. Node yang mengukur di sini bisa mengisi satu lagi.",
    "Fill one cell of the city's Index from this node": "Isi satu sel Index kota dari node ini",
    "Open index.fab.city, find a cell of {place} with no source, and see whether this node already holds the figure.":
        "Buka index.fab.city, cari sel {place} yang belum punya sumber, dan lihat apakah node ini sudah punya angkanya.",
    "The nearest place to make or fix something is {near}, the only one within {km} km.":
        "Tempat terdekat untuk membuat atau memperbaiki barang ada {near}, satu-satunya dalam jarak {km} km.",
    "The nearest place to make or fix something is {near}, one of {n} within {km} km.":
        "Tempat terdekat untuk membuat atau memperbaiki barang ada {near}, salah satu dari {n} dalam jarak {km} km.",
    "No fab lab is listed within {km} km.": "Tidak ada fab lab yang terdaftar dalam jarak {km} km.",
    "Start a shared bench before a lab": "Mulai meja kerja bersama sebelum punya lab",
    "No fab lab is listed within {km} km of here.": "Tidak ada fab lab yang terdaftar dalam jarak {km} km dari sini.",
    "Put tools and a table in one room, one evening a week, and see who comes.":
        "Taruh perkakas dan sebuah meja di satu ruangan, satu malam dalam seminggu, dan lihat siapa yang datang.",

    # --- the land
    "{green} of the ground {within} is green, and {built} is built on.": "{green} lahan {within} masih hijau, dan {built} sudah terbangun.",
    "The surface here runs {deg} °C hotter than the land around it.": "Permukaan di sini {deg} °C lebih panas daripada lahan di sekitarnya.",
    "The surface here is no hotter than the land around it.": "Permukaan di sini tidak lebih panas daripada lahan di sekitarnya.",
    "The surface runs {deg} °C hotter than the land around it, with {green} of the ground green.":
        "Permukaannya {deg} °C lebih panas daripada lahan di sekitarnya, dengan {green} lahan yang hijau.",
    "The surface runs {deg} °C hotter than the land around it.": "Permukaannya {deg} °C lebih panas daripada lahan di sekitarnya.",
    "Shade and soak the hardest ground": "Teduhkan dan resapkan tanah yang paling keras",
    "Pick the hottest stretch of street, and plant or shade twenty metres of it before the next hot season.":
        "Pilih ruas jalan yang paling panas, lalu tanami atau naungi dua puluh meter di antaranya sebelum musim panas berikutnya.",
    "Water from {ha} ha of higher ground passes this point.": "Air dari {ha} ha lahan yang lebih tinggi melewati titik ini.",
    "Slow the water where it gathers": "Perlambat air di tempat ia berkumpul",
    "Rain from {ha} ha of higher ground runs past this point.": "Air hujan dari {ha} ha lahan yang lebih tinggi mengalir melewati titik ini.",
    "After the next heavy rain, mark where water stands, and dig one soakaway there.":
        "Setelah hujan lebat berikutnya, tandai tempat air menggenang, dan gali satu sumur resapan di sana.",
    "Little water arrives from above: {ha} ha of higher ground drains past this point.":
        "Hanya sedikit air datang dari atas: {ha} ha lahan yang lebih tinggi mengalir lewat titik ini.",
    "{trees} of the land is under trees, and {crops} is farmed.": "{trees} lahan tertutup pepohonan, dan {crops} digarap untuk pertanian.",
    "The satellite counts {n} buildings {within}, along {km} km of road.": "Satelit menghitung {n} bangunan {within}, di sepanjang {km} km jalan.",

    # --- needs
    "On {over} of the {days} days the node measured, the air outside was over the WHO guideline for a day.":
        "Pada {over} dari {days} hari yang diukur node, udara di luar melewati pedoman harian WHO.",
    "On none of the {days} days the node measured was the air outside over the WHO guideline for a day.":
        "Dari {days} hari yang diukur node, tidak satu hari pun udara di luar melewati pedoman harian WHO.",
    "Build sensors with the neighbours, and agree what to do on a bad day": "Rakit sensor bersama tetangga, dan sepakati apa yang dilakukan saat udara buruk",
    "{homes} homes send this node the air outside their doors. On {over} of the {days} days they measured together, more than half of them were over the WHO guideline for a day.":
        "{homes} rumah mengirim udara di luar pintunya ke node ini. Pada {over} dari {days} hari yang mereka ukur bersama, lebih dari separuhnya melewati pedoman harian WHO.",
    "{homes} homes send this node the air outside their doors. On none of the {days} days they measured together were more than half of them over the WHO guideline for a day.":
        "{homes} rumah mengirim udara di luar pintunya ke node ini. Dari {days} hari yang mereka ukur bersama, tidak satu hari pun lebih dari separuhnya melewati pedoman harian WHO.",
    "Build one air cleaner with the homes that measure, and see what it does on a bad day":
        "Rakit satu pembersih udara bersama rumah-rumah yang mengukur, dan lihat hasilnya saat udara buruk",
    "On {over} of the {days} days that {homes} homes measured together, the air outside more than half of them was over the WHO guideline for a day.":
        "Pada {over} dari {days} hari yang diukur bersama oleh {homes} rumah, udara di luar lebih dari separuhnya melewati pedoman harian WHO.",
    "Ask the homes that send their readings which one gives a room, build one fan-and-filter box for it, and read that home's own node on the next bad day.":
        "Tanyakan kepada rumah-rumah yang mengirim bacaannya siapa yang menyediakan satu ruangan, rakit satu kotak kipas dan filter untuk ruangan itu, dan baca node rumah itu sendiri saat udara buruk berikutnya.",
    "planetai config set AGGREGATE_TOKEN, then three homes or more sending their outdoor air for two weeks":
        "planetai config set AGGREGATE_TOKEN, lalu tiga rumah atau lebih mengirim udara luarnya selama dua minggu",
    "The air outside was over the WHO guideline on {over} of the {days} days the node measured.":
        "Udara di luar melewati pedoman WHO pada {over} dari {days} hari yang diukur node.",
    "Hold one evening to assemble two kits, and write down who closes which window when the figure passes the guideline.":
        "Luangkan satu malam untuk merakit dua kit, dan tulis siapa menutup jendela yang mana saat angkanya melewati pedoman.",
    "clinic or pharmacy": "klinik atau apotek",
    "clinic": "klinik",
    "school": "sekolah",
    "clinics or pharmacies": "klinik atau apotek",
    "schools": "sekolah",
    "A {what} is drawn within a kilometre.": "Ada {what} yang tergambar dalam jarak satu kilometer.",
    "The nearest {what} drawn is about {km} km away.": "Di peta, {what} terdekat sekitar {km} km dari sini.",
    "No {what} is drawn {within}.": "Tidak ada {what} yang tergambar {within}.",
    "The public map shows {n} {what} {within}, and it holds {share} of the buildings here.":
        "Peta umum menunjukkan {n} {what} {within}, dan peta itu memuat {share} bangunan di sini.",
    "The public map shows {n} {what} {within}.": "Peta umum menunjukkan {n} {what} {within}.",
    "Ask who walks to the {place}, and what would shorten the way": "Tanyakan siapa yang berjalan kaki ke {place}, dan apa yang bisa memperpendek jalannya",
    "Ask ten neighbours how they get there and what it costs them, and take the answers to the neighbourhood council.":
        "Tanyai sepuluh tetangga bagaimana mereka ke sana dan berapa biayanya, lalu bawa jawabannya ke rapat warga.",
    "A market is drawn within a kilometre.": "Ada pasar yang tergambar dalam jarak satu kilometer.",
    "The nearest market drawn is about {km} km away.": "Di peta, pasar terdekat sekitar {km} km dari sini.",
    "The water here comes by truck ({who}).": "Air di sini datang dengan truk ({who}).",
    "The water here is bought bottled ({who}).": "Air di sini dibeli dalam kemasan ({who}).",
    "The water here is rain kept from the roof.": "Air di sini adalah air hujan yang ditampung dari atap.",
    "The water here comes from a well ({who}).": "Air di sini berasal dari sumur ({who}).",
    "The water here comes from a spring ({who}).": "Air di sini berasal dari mata air ({who}).",
    ", in the same basin": ", di daerah aliran yang sama",
    ", in another basin": ", di daerah aliran yang lain",
    ", outside the basins this node holds": ", di luar daerah aliran yang dicatat node ini",
    ", from works {near}": ", dari instalasi {near}",
    "The water here is piped by {who}{works}{basin}.": "Air di sini disalurkan lewat pipa oleh {who}{works}{basin}.",
    "fails at times": "kadang mati",
    "fails often": "sering mati",
    "trucks": "truk",
    "a well": "sumur",
    "a spring": "mata air",
    "bottled water": "air kemasan",
    "rain": "air hujan",
    "It {holds}, and {fill} fill the gap.": "Pasokannya {holds}, dan {fill} menutup kekurangannya.",
    "It {holds}, and {fill} fills the gap.": "Pasokannya {holds}, dan {fill} menutup kekurangannya.",
    "It {holds}.": "Pasokannya {holds}.",
    "Count the days the tap is dry": "Hitung hari ketika keran mati",
    "Keep a tally on one street for a month: each dry day, each truck bought and what it paid.":
        "Catat di satu ruas jalan selama sebulan: setiap hari tanpa air, setiap truk yang dibeli dan berapa harganya.",
    "What breaks here can be mended {near}.": "Barang yang rusak di sini bisa diperbaiki {near}.",
    "A place to make and fix things is {near}, the only one within {km} km.":
        "Tempat untuk membuat dan memperbaiki barang ada {near}, satu-satunya dalam jarak {km} km.",
    "A place to make and fix things is {near}, one of {n} within {km} km.":
        "Tempat untuk membuat dan memperbaiki barang ada {near}, salah satu dari {n} dalam jarak {km} km.",
    "Hold a repair evening": "Adakan malam perbaikan barang",
    "Bring five broken things to one table, and see which can be mended with what is at hand.":
        "Bawa lima barang rusak ke satu meja, dan lihat mana yang bisa diperbaiki dengan apa yang ada.",

    # --- how the place behaves
    "The satellite counted {now} buildings here in {now_year}, up from {then} in {then_year}.":
        "Satelit menghitung {now} bangunan di sini pada {now_year}, naik dari {then} pada {then_year}.",
    "The satellite counted {now} buildings here in {now_year}, against {then} in {then_year}.":
        "Satelit menghitung {now} bangunan di sini pada {now_year}, dibanding {then} pada {then_year}.",
    " More roofs, less soak, more heat: each feeds the next.":
        " Makin banyak atap, makin sedikit resapan, makin panas, dan masing-masing mendorong yang lain.",
    "Agree a rule for new ground": "Sepakati aturan untuk lahan yang baru dibangun",
    "{then} buildings in {then_year}, {now} in {now_year}.": "{then} bangunan pada {then_year}, {now} pada {now_year}.",
    "Write one line the neighbourhood council can hold a builder to: what each new roof gives back in shade, or in ground that soaks.":
        "Tulis satu kalimat yang bisa dipegang rapat warga terhadap pembangun: apa yang dikembalikan setiap atap baru, berupa keteduhan atau tanah resapan.",
    "{share} of the buildings the satellite sees are on the public map.": "{share} bangunan yang terlihat satelit sudah ada di peta umum.",
    " What is not drawn is not planned for.": " Yang tidak tergambar tidak ikut direncanakan.",
    "Map the missing buildings and paths together": "Petakan bersama bangunan dan jalan setapak yang belum ada",
    "Only {share} of the buildings the satellite sees are on the public map.": "Baru {share} bangunan yang terlihat satelit ada di peta umum.",
    "Spend two hours on openstreetmap.org with a neighbour, and draw the buildings of one street.":
        "Habiskan dua jam di openstreetmap.org bersama tetangga, dan gambar bangunan di satu ruas jalan.",
    "At least {share}% of the power used here is made by burning fuel, so every hour of use here adds to it.":
        "Sedikitnya {share}% listrik yang dipakai di sini dibuat dengan membakar bahan bakar, jadi setiap jam pemakaian ikut menambahnya.",
    "The node measures in none of its {m} cells.": "Node ini belum mengukur di satu pun dari {m} selnya.",
    "The node measures in {n} of its {m} cells.": "Node ini mengukur di {n} dari {m} selnya.",
    " What happens in the others reaches nobody.": " Apa yang terjadi di sel lain tidak sampai ke siapa pun.",
    "Lend a kit to a neighbour in a cell nobody measures": "Pinjamkan satu kit kepada tetangga di sel yang belum diukur siapa pun",
    "Open Place at Cell scale, pick an open cell, and ask one family in it to keep a sensor for a month.":
        "Buka Place pada skala sel, pilih sel yang masih kosong, dan minta satu keluarga di sana merawat sebuah sensor selama sebulan.",

    # --- the street
    "to eat": "tempat makan",
    "to stay": "tempat menginap",
    "shop": "toko",
    "shops": "toko",
    "service": "layanan",
    "services": "layanan",
    "place of worship": "tempat ibadah",
    "places of worship": "tempat ibadah",
    "place": "tempat",
    "places": "tempat",
    "{n} kinds of place are drawn {within}: {list}.": "{n} jenis tempat tergambar {within}: {list}.",
    "{n} kind of place is drawn {within}: {list}.": "{n} jenis tempat tergambar {within}: {list}.",
    "No shop, café or service is drawn {within}.": "Tidak ada toko, kafe, atau layanan yang tergambar {within}.",
    "More places house visitors than sell what people need from day to day.":
        "Lebih banyak tempat yang menampung tamu daripada yang menjual kebutuhan sehari-hari.",
    "Give one ground floor a second use that serves the people who live here":
        "Beri satu lantai dasar kegunaan kedua yang melayani warga yang tinggal di sini",
    "{stay} to stay {within}, against {shops} and {services}.": "{stay} untuk menginap {within}, dibanding {shops} dan {services}.",
    "Find one ground floor that is closed most of the day, and ask its owner for two mornings a week.":
        "Cari satu lantai dasar yang tutup hampir sepanjang hari, dan minta dua pagi seminggu kepada pemiliknya.",
    "{n} businesses a square kilometre, along {km} km of road.": "{n} usaha per kilometer persegi, di sepanjang {km} km jalan.",
    "Open one shared space for a season, and see who comes": "Buka satu ruang bersama selama satu musim, dan lihat siapa yang datang",
    "{n} businesses a square kilometre along {km} km of road leave few places to meet by chance.":
        "Hanya {n} usaha per kilometer persegi di sepanjang {km} km jalan, jadi sedikit tempat untuk bertemu tanpa janji.",
    "Ask the neighbourhood council for one unused ground floor or yard for three months, with a table, shade and a notice board.":
        "Minta kepada rapat warga satu lantai dasar atau halaman kosong selama tiga bulan, lengkap dengan meja, naungan, dan papan pengumuman.",
    "{share} of the buildings are shops or workplaces.": "{share} bangunan adalah toko atau tempat kerja.",
    "No building {within} is drawn as a shop or a workplace.": "Tidak ada bangunan {within} yang tergambar sebagai toko atau tempat kerja.",

    # --- what the node does not hold, and how to fill it
    "The node does not hold {what} yet.": "Node ini belum menyimpan {what}.",
    "On the node: {fill}. Then open Place again.": "Di node: {fill}. Lalu buka Place lagi.",
    "the rivers and basins round this place": "data sungai dan daerah aliran di sekitar tempat ini",
    "where the grid's power comes from": "asal listrik di jaringan",
    "what stands round it: buildings, roads, shops, green": "apa yang berdiri di sekitarnya: bangunan, jalan, toko, lahan hijau",
    "this place on the Fab City Index": "posisi tempat ini di Fab City Index",
    "the air outside over a year": "data udara luar selama setahun",
    "where rain runs across the ground": "arah aliran air hujan di permukaan tanah",
    "the nearest place to make and fix things": "tempat terdekat untuk membuat dan memperbaiki barang",
    "what the satellite counts here, year by year": "hitungan satelit di sini dari tahun ke tahun",
    "how hot the ground gets": "seberapa panas permukaan tanahnya",
    "trees and farmed land from the satellite": "pohon dan lahan pertanian dari satelit",
    "where the water comes from": "asal airnya",
    "what the homes round it measure together": "apa yang diukur bersama oleh rumah-rumah di sekitarnya",
    "which of its cells the node holds": "sel mana yang dipegang node ini",
    "Find where this place's water goes": "Cari tahu ke mana air tempat ini mengalir",
    "Find where the power comes from": "Cari tahu dari mana listriknya berasal",
    "Count what stands here": "Hitung apa saja yang ada di sini",
    "Choose this node's place on the Fab City Index": "Pilih tempat node ini di Fab City Index",
    "Measure the air outside for a month": "Ukur udara di luar selama sebulan",
    "See where the rain runs": "Lihat ke mana air hujan mengalir",
    "Look for the nearest place to make and fix": "Cari tempat terdekat untuk membuat dan memperbaiki",
    "Say where this place's water comes from": "Catat dari mana air tempat ini berasal",
    "turn on the place pack in Set up › Packs": "nyalakan pack place di Set up › Packs",
    "give the earth-engine pack its key, then planetai run place refresh": "beri pack earth-engine kuncinya, lalu jalankan planetai run place refresh",
    "turn on the surface-heat pack in Set up › Packs": "nyalakan pack surface-heat di Set up › Packs",
    "planetai run terrain fetch": "jalankan planetai run terrain fetch",
    "turn on the earth-engine pack in Set up › Packs": "nyalakan pack earth-engine di Set up › Packs",
    "planetai run hydro fetch": "jalankan planetai run hydro fetch",
    "planetai run energy fetch": "jalankan planetai run energy fetch",
    "planetai place": "jalankan planetai place",
    "set MAKE_ENABLED=1, then planetai restart": "atur MAKE_ENABLED=1, lalu jalankan planetai restart",
    "an outdoor sensor of your own, measuring for 30 days": "pasang sensor luar milik sendiri yang mengukur selama 30 hari",
    "planetai update": "jalankan planetai update",
    "planetai config set SUPPLY_SOURCES": "jalankan planetai config set SUPPLY_SOURCES",
}
