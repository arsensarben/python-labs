import os

# Трюк для консолі: вирівнюємо ширину всіх символів пробілами,
# щоб сітка не "пливла" через різні розміри емодзі.
TILES_CONSOLE = {
    "#": "██",       # Стіна (широка)
    ".": "  ",      # Підлога (узка точка, добиваємо пробілами по бокам)
    "@": "😎",       # Гравець (широкий)
    "K": "🗝️ ",      # Ключ (іноді узкий, додаємо пробіл справа)
    "D": "🔒",       # Двері (широкі)
    "E": "🏁",       # Вихід (широкий)
    " ": "  "       # Пустота за картою (якщо потрібно)
}

class GameLevel:
    def __init__(self, filepath: str):
        self.grid = []
        self.player_pos = [0, 0]
        self.load_from_txt(filepath)

    def load_from_txt(self, filepath: str):
        """Парсит текстовий файл і знаходить стартову позицію гравця."""
        with open(filepath, 'r', encoding='utf-8') as file:
            lines = file.readlines()

        for y, line in enumerate(lines):
            row = list(line.strip()) # Прибираємо скриті символи переноса строки
            
            # Шукаємо гравця при загрузці, щоб відокремити його від статичної карти
            if "@" in row:
                x = row.index("@")
                self.player_pos = [x, y]
                row[x] = "." # Замінюємо місце під гравцем на звичайну підлогу
                
            self.grid.append(row)

    def render_console(self):
        """Отрисовывает карту в терминале с красивыми эмодзи."""
        # Очистка экрана (cls для Windows, clear для Linux/Mac)
        os.system('cls' if os.name == 'nt' else 'clear')
        
        for y in range(len(self.grid)):
            row_str = ""
            for x in range(len(self.grid[y])):
                # Якщо на цих координатах гравець - рисуємо його поверх карти
                if [x, y] == self.player_pos:
                    row_str += TILES_CONSOLE["@"]
                else:
                    # Або малюємо то, що лежить в матриці
                    cell_type = self.grid[y][x]
                    row_str += TILES_CONSOLE.get(cell_type, "?")
            print(row_str)

# Тестовий запуск:
if __name__ == "__main__":
    # Перевіряємо, як загружается і виглядає карта
    level = GameLevel("level1.txt")
    level.render_console()