# FEBRIANSTORE SUPPORT — versi awal

Bot Telegram pendamping (Python 3.10+, tanpa paket eksternal). Tidak mengubah bot auto order.

## Aktivasi
1. Buka https://t.me/BotFather, kirim `/newbot`, pilih nama dan username yang tersedia dan berakhiran `bot`. Simpan token sebagai rahasia. Jangan kirim token ke chat atau grup.
2. Ekstrak file pada komputer/server Python yang berjalan terus. Atur environment variable `BOT_TOKEN` melalui secret manager hosting atau terminal pribadi. Jalankan `python bot.py`. Jangan gunakan token bot auto order yang ada.
3. Owner, Dila, Rina membuka bot, kirim `/start` lalu `/id`. Kumpulkan angka ID Telegram mereka (bukan password). Isi environment `ADMIN_IDS` dengan ID yang memang diberi akses admin, dipisah koma. Restart program. Semua ID yang diizinkan memiliki wewenang sama pada versi ini; masukkan hanya yang benar-benar perlu akses.
4. Atur `DB_PATH` ke lokasi disk persisten yang hanya dapat diakses operator. Jika tidak diatur, database berada di folder bot. Jalankan hanya satu instance polling. Backup database secara aman. Jangan menyimpan database di repository publik.
5. Edit `catalog.txt` untuk menyesuaikan produk dan kontak. Pastikan semua username masih benar.
6. Uji menggunakan akun Telegram pelanggan dan admin. Gunakan data fiktif terlebih dahulu.

Hosting: perlu lingkungan Python yang aktif terus dan mendukung disk persisten. Biaya tergantung penyedia. Bot akan berhenti merespons jika program dimatikan. Menggunakan HP untuk mengelola bot Telegram bisa, tetapi hosting tetap diperlukan.

## Menu pengguna
- Katalog Reseller, Request Stok, Klaim Garansi, Cek Status Garansi, Riwayat Klaim, Hubungi Admin.
- Klaim: satu produk dan variasi, hingga 50 akun per batch. Klaim diterima belum berarti valid atau disetujui. Bukti transaksi diverifikasi manual oleh admin melalui kanal pribadi.
- Request stok: produk | variasi | jumlah. Tidak mengikat sebagai pesanan.

## Admin
Ketik `/admin`, `/antrian`, `/stokrequest`, `/detail FBR-000001`.
Contoh `/update FBR-000001 report Sudah dilaporkan ke supplier`.
Status klaim: diterima, report, refund, replace, selesai, ditolak.
Contoh `/requestupdate REQ-000001 tersedia Silakan cek bot order`.
Status request: diterima, dicari, tersedia, ditutup.
Catatan status terlihat oleh pelanggan; jangan mengisi informasi internal atau kredensial.

## Batasan versi ini
- Tidak terintegrasi dengan transaksi, stok, saldo, Trello atau refund otomatis. Admin harus memvalidasi kode unik, kepemilikan dan masa garansi di sistem penjualan. Katalog tidak memiliki harga real-time.
- Status berlaku untuk satu batch, tidak untuk masing-masing akun; tandai selesai hanya saat seluruh batch selesai. Untuk kasus campuran, gunakan Trello sebagai rincian internal dan catatan publik untuk progres.
- Pendeteksian duplikat kode+email untuk klaim non-ditolak; klaim ulang yang sah perlu penanganan manual oleh admin.
- Antrian dan riwayat menampilkan 20 item terbaru saja; ID klaim lama masih dapat dicari langsung. Tidak ada dashboard web.
- Data disimpan di SQLite; database tidak terenkripsi secara bawaan. Batasi akses, buat backup, dan tetapkan retensi data. Jangan kirim password, 2FA atau informasi pembayaran sensitif. Beri tahu pelanggan bahwa data digunakan untuk pelayanan garansi.
- Notifikasi Telegram adalah best effort; jika buyer memblokir bot, status tetap tersimpan.
- Belum diuji dengan token Telegram aktif. Pengujian lokal tidak menggantikan pengujian sebelum produksi.
