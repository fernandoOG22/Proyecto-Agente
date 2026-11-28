from ollama import chat

MODELO = "gemma4:e2b"


def iniciar_chat() -> None:
    print("Analizador de registros Syslog")
    print("Escribe 'salir' para terminar.\n")

    while True:
        pregunta = input("Tú: ").strip()

        if pregunta.lower() == "salir":
            print("Chat terminado.")
            break

        if not pregunta:
            continue

        respuesta = chat(
            model=MODELO,
            messages=[
                {
                    "role": "user",
                    "content": pregunta,
                }
            ],
        )

        print(f"Agente: {respuesta.message.content}\n")


if __name__ == "__main__":
    iniciar_chat()
