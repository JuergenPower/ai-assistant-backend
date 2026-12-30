from auth.provisioning import prompt_and_create_user


def main() -> None:
    prompt_and_create_user(is_admin=True)


if __name__ == "__main__":
    main()
