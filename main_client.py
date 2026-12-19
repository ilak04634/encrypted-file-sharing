"""Запуск клиента. START_MODE задаёт режим gui или application."""

# "gui" OR "application"
START_MODE = "application"


if __name__ == "__main__":
    try:
        if START_MODE == "gui":
            from client.GUI import main
        elif START_MODE == "application":
            from client.application import main
        else:
            raise ValueError("Выберите START_MODE: gui или application")

        raise SystemExit(main())
    except (EOFError, KeyboardInterrupt):
        print("Работа остановлена.")
    except Exception as error:
        print("Ошибка:", error)
