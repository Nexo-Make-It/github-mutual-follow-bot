
import os
import json
import requests
from pathlib import Path

API = "https://api.github.com"
TOKEN = os.environ["GH_TOKEN"]
STATE_FILE = Path("state.json")

HEADERS = {
    "Authorization": f"Bearer {TOKEN}",
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28"
}


def get_users(endpoint):
    users = set()
    page = 1

    while True:
        response = requests.get(
            f"{API}{endpoint}",
            headers=HEADERS,
            params={"per_page": 100, "page": page},
            timeout=30
        )
        response.raise_for_status()

        data = response.json()
        users.update(user["login"] for user in data)

        if len(data) < 100:
            break

        page += 1

    return users


def follow(username):
    response = requests.put(
        f"{API}/user/following/{username}",
        headers=HEADERS,
        timeout=30
    )
    response.raise_for_status()

    check = requests.get(
        f"{API}/user/following/{username}",
        headers=HEADERS,
        timeout=30
    )

    if check.status_code == 204:
        print(f"CONFIRMED FOLLOW: {username}")
        return True

    print(f"FOLLOW NOT VERIFIED: {username}")
    return False


def unfollow(username):
    response = requests.delete(
        f"{API}/user/following/{username}",
        headers=HEADERS,
        timeout=30
    )
    response.raise_for_status()

    check = requests.get(
        f"{API}/user/following/{username}",
        headers=HEADERS,
        timeout=30
    )

    if check.status_code == 404:
        print(f"CONFIRMED UNFOLLOW: {username}")
        return True

    print(f"UNFOLLOW NOT VERIFIED: {username}")
    return False


def load_state():
    if not STATE_FILE.exists():
        raise FileNotFoundError(
            "Existing state.json is missing. "
            "Refusing to initialize a new baseline automatically."
        )

    with STATE_FILE.open("r", encoding="utf-8") as file:
        state = json.load(file)

    required = {"initialized", "followers", "following", "bot_followed"}

    if not required.issubset(state):
        raise ValueError("Invalid state.json. Migration required.")

    return state


def save_state(followers, following, bot_followed):
    state = {
        "initialized": True,
        "followers": sorted(followers),
        "following": sorted(following),
        "bot_followed": sorted(bot_followed)
    }

    temp_file = STATE_FILE.with_suffix(".tmp")

    with temp_file.open("w", encoding="utf-8") as file:
        json.dump(state, file, indent=2)

    temp_file.replace(STATE_FILE)
    print("State successfully saved.")


def main():
    print("GitHub Mutual Follow Bot Started")

    user = requests.get(
        f"{API}/user",
        headers=HEADERS,
        timeout=30
    )
    user.raise_for_status()
    print("Authenticated account:", user.json()["login"])

    old_state = load_state()

    old_bot_followed = set(old_state["bot_followed"])

    followers = get_users("/user/followers")
    following = get_users("/user/following")

    # Follow only new followers.
    to_follow = followers - following

    # Unfollow only accounts previously followed by this bot.
    to_unfollow = (old_bot_followed - followers) & following

    print("\n========== REPORT ==========")
    print("Followers:", len(followers))
    print("Following:", len(following))
    print("New accounts to follow:", len(to_follow))
    print("Bot-managed unfollows:", len(to_unfollow))
    print("Previously bot-followed:", len(old_bot_followed))

    bot_followed = old_bot_followed.copy()

    for username in sorted(to_follow):
        if follow(username):
            bot_followed.add(username)

    for username in sorted(to_unfollow):
        if unfollow(username):
            bot_followed.discard(username)

    # Never save an assumed following list.
    updated_following = get_users("/user/following")

    # Remove ownership records for accounts no longer followed.
    bot_followed.intersection_update(updated_following)

    save_state(followers, updated_following, bot_followed)

    print("\n========== FINAL REPORT ==========")
    print("Actual following:", len(updated_following))
    print("Bot-managed accounts:", len(bot_followed))
    print("Synchronization completed!")


if __name__ == "__main__":
    main()
