"""python -m yonlendirici          kendi kurumunda kur ve çalıştır
python -m yonlendirici --demo   girişsiz, örnek mesajlarla dene
"""

from yonlendirici.calistir import baslat
from yonlendirici.web import uygulama

if __name__ == "__main__":
    baslat("Mesaj Yönlendirici", 5004, uygulama)
