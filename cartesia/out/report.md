# Cartesia Turkish word timestamps vs MMS_FA forced alignment

Model and voice: sonic-3 fa7bfcdc-603c-4bf1-a600-a371400d2f8c 2025-04-16

## Timing (Cartesia minus aligner, ms)

| mode | edge | words | median abs | p90 abs | mean signed | within 50 ms | within 100 ms |
|---|---|---|---|---|---|---|---|
| default | start | 189 | 25 | 65 | -23 | 147 of 189 (71%–83%) | 187 of 189 (96%–100%) |
| default | end | 189 | 34 | 93 | +39 | 127 of 189 (60%–73%) | 172 of 189 (86%–94%) |
| normalized | start | 226 | 28 | 67 | -25 | 173 of 226 (71%–82%) | 222 of 226 (96%–99%) |
| normalized | end | 226 | 33 | 89 | +34 | 155 of 226 (62%–74%) | 209 of 226 (88%–95%) |

## Start error by sentence tag (median abs ms, default mode)

| tag | words | median abs | p90 abs |
|---|---|---|---|
| plain | 31 | 28 | 65 |
| long-word | 27 | 29 | 85 |
| apostrophe | 24 | 27 | 55 |
| dotted-i | 16 | 28 | 92 |
| number | 26 | 21 | 51 |
| abbrev | 16 | 23 | 67 |
| question | 22 | 24 | 74 |
| short | 8 | 17 | 47 |
| mixed | 19 | 29 | 65 |

## LiveKit plugin alignment (sentences where every returned word was matched)

- default: 40 of 40 sentences
- normalized: 31 of 40 sentences
  - s19 breaks at word 2 of 5: `on` (returned: Toplantı | on | dört | otuz'da | başlayacak.)
  - s20 breaks at word 3 of 9: `iki` (returned: Siparişinizin | tutarı | iki | yüz | kırk | dokuz | virgül | dokuz | lira.)
  - s21 breaks at word 4 of 6: `üçüncü` (returned: Takım | bu | sezon | üçüncü | Lig'e | düştü.)
  - s22 breaks at word 2 of 9: `on` (returned: Randevunuz | on | iki | Mart | iki | bin | yirmi | yedi | tarihinde.)
  - s23 breaks at word 2 of 14: `sıfır` (returned: Lütfen | sıfır | beş, | üç | iki. | bir | iki | üç. | dört | beş. | altı | yedi. | numarasını | arayın.)
  - s24 breaks at word 3 of 11: `on` (returned: Fiyatlar | yüzde | on | beş | arttı, | yani | yüzde | on | beş | daha | pahalı.)
  - s25 breaks at word 3 of 8: `bin` (returned: Bu | yıl | bin | iki | yüz | elli | başvuru | aldık.)
  - s26 breaks at word 1 of 4: `doktor` (returned: doktor | Yılmaz | sizi | bekliyor.)
  - s29 breaks at word 2 of 5: `doktor` (returned: Prof. | doktor | Kaya | derse | girmedi.)

## Largest start errors (default mode)

| id | word | start err ms | end err ms |
|---|---|---|---|
| s33 | aynı | -125 | -19 |
| s08 | yeni | -119 | +29 |
| s17 | esti. | -97 | +121 |
| s18 | itiraz | -92 | +28 |
| s38 | ali | -88 | +50 |
| s08 | kurduk. | -87 | +40 |
| s10 | ertelemeyi | -85 | +22 |
| s32 | iyi? | -84 | +65 |
| s15 | çıktı. | -82 | +85 |
| s10 | çoğu | -74 | +46 |
