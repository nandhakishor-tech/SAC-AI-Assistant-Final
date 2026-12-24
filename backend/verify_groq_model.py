from groq import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    AuthenticationError,
    Groq,
)

if __package__:
    from .config import Config
else:
    from config import Config


def main():
    if (
        not Config.GROQ_API_KEY
        or Config.GROQ_API_KEY == "your_groq_api_key_here"
        or not Config.GROQ_MODEL
    ):
        print("Set GROQ_API_KEY and GROQ_MODEL in backend\\.env first.")
        return 1

    client = Groq(
        api_key=Config.GROQ_API_KEY,
        timeout=Config.GROQ_TIMEOUT_MS / 1000,
        max_retries=0,
    )
    try:
        model_response = client.models.list()
        model_ids = {model.id for model in model_response.data}
    except AuthenticationError:
        print("Groq authentication failed. Check GROQ_API_KEY.")
        return 1
    except APITimeoutError:
        print("The Groq model-list request timed out.")
        return 1
    except APIConnectionError:
        print("Could not connect to Groq to list models.")
        return 1
    except APIStatusError as error:
        print("Groq model-list request failed (HTTP {}).".format(error.status_code))
        return 1
    finally:
        client.close()

    if Config.GROQ_MODEL not in model_ids:
        print("GROQ_MODEL was not returned for this API key. Choose a listed model.")
        return 1

    print("Configured Groq model is available to this API key.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
