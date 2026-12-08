# SisaJahit — Flask + akun pengguna

## Fitur
- Registrasi, login, dan logout.
- Password disimpan sebagai hash, bukan teks biasa.
- Setiap analisis terhubung ke `user_id`; halaman riwayat hanya mengambil data milik akun yang sedang login.
- Foto analisis juga dilindungi: hanya pemilik analisis yang dapat mengakses file fotonya melalui route aplikasi.
- Upload dari galeri atau kamera perangkat (`capture="environment"`), format JPG/PNG/WEBP, maksimal 8 MB.
- Perkiraan warna dominan dengan Pillow dan ide produk sederhana.
- Panduan menggunakan kartu mainan Amazon/Funland sebagai objek pembanding. Konversi ukuran fisik kain dari kartu belum diterapkan.

## Menjalankan di Windows
```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```
Buka http://127.0.0.1:5000.

## Catatan sebelum deploy
1. Set environment variable `SECRET_KEY` dengan nilai acak yang panjang dan rahasia. Jangan gunakan nilai default.
2. Gunakan HTTPS di server produksi.
3. Untuk penggunaan multi-user/produksi, disarankan migrasi SQLite ke PostgreSQL. SQLite cukup untuk uji coba dan demo skala kecil.
4. Folder `static/uploads` dan database perlu persistent storage serta backup. Jangan letakkan data pengguna pada filesystem sementara.
5. Tambahkan perlindungan CSRF, pembatasan percobaan login, kebijakan privasi, dan mekanisme penghapusan akun/data sebelum aplikasi dibuka untuk publik.
6. Fitur login memisahkan riwayat berdasarkan akun, tetapi belum menyediakan verifikasi email atau reset password.

## Struktur data
- `users`: data akun (`id`, `name`, `email`, `password_hash`).
- `analyses`: hasil analisis dengan `user_id` sebagai foreign key ke `users.id`.

Database `sisajahit.db` dibuat otomatis ketika aplikasi pertama kali dijalankan.
