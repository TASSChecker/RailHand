# RailHand

Исходный проект экранного наложения двух 3D-кистей поверх Madadev RTS.

## Состав
- `RailHand_Overlay/` — Windows overlay с ручным позиционированием двух рук.
- `legacy/RailHand_0.2/` — предыдущий редактор профилей и анализатор моделей.

## Запуск
Windows 10/11, Python 3.10+. См. `RailHand_Overlay/README.md`.

## Важно
Это dev-исходники, не проверенный готовый EXE. Overlay пока не читает телеметрию Madadev RTS и не анимирует руки автоматически. Нужен оконный или borderless режим; эксклюзивный fullscreen может не показывать сторонний overlay.

Модель `Hand.ply` предоставлена Artec Group Inc. по CC BY 3.0; текст атрибуции находится в `RailHand_Overlay/assets/Hand_license.txt`.
