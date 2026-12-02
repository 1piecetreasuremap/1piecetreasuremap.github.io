"""Discord helper for the scheduled jobs. The token comes from the DISCORD_TOKEN secret."""
import json
import os
import time
import urllib.error
import urllib.request

GUILD_ID = "1574850799199068343"  # the only server allowed
API = "https://discord.com/api/v10"
DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")


class BotError(Exception):
    pass


def call(method, path, body=None):
    token = os.environ.get("DISCORD_TOKEN", "").strip()
    if not token:
        raise BotError("The DISCORD_TOKEN secret is missing.")
    data = None if body is None else json.dumps(body).encode()
    for _ in range(3):
        request = urllib.request.Request(API + path, data=data, method=method, headers={
            "Authorization": "Bot " + token, "Content-Type": "application/json",
            "User-Agent": "DiscordBot (https://1piecetreasuremap.github.io, 1.0)"})
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.loads(response.read() or b"null")
        except urllib.error.HTTPError as error:
            if error.code == 429:
                try:
                    wait = float(json.loads(error.read()).get("retry_after", 1))
                except (ValueError, TypeError, AttributeError):
                    wait = 1.0
                if wait > 60:
                    raise BotError("Discord asked the bot to wait.")
                time.sleep(wait)
                continue
            raise BotError("Discord error %s" % error.code)
        except urllib.error.URLError:
            raise BotError("Could not reach Discord.")
    raise BotError("Discord is rate limiting the bot.")


def channels():
    return call("GET", "/guilds/%s/channels" % GUILD_ID)


def find(items, channel_id):
    for item in items:
        if item["id"] == channel_id:
            return item
    raise BotError("That channel is not in the server.")


def send_file(channel_id, path, content=""):
    """Post one picture (with optional text) to a channel."""
    import uuid
    token = os.environ.get("DISCORD_TOKEN", "").strip()
    if not token:
        raise BotError("The DISCORD_TOKEN secret is missing.")
    edge = uuid.uuid4().hex
    payload = json.dumps({"content": content, "allowed_mentions": {"parse": []},
                          "attachments": [{"id": 0, "filename": os.path.basename(path)}]})
    with open(path, "rb") as handle:
        picture = handle.read()
    body = ("--%s\r\nContent-Disposition: form-data; name=\"payload_json\"\r\nContent-Type: application/json\r\n\r\n%s\r\n"
            "--%s\r\nContent-Disposition: form-data; name=\"files[0]\"; filename=\"%s\"\r\nContent-Type: image/jpeg\r\n\r\n"
            % (edge, payload, edge, os.path.basename(path))).encode() + picture + ("\r\n--%s--\r\n" % edge).encode()
    request = urllib.request.Request(API + "/channels/%s/messages" % channel_id, data=body, method="POST", headers={
        "Authorization": "Bot " + token, "Content-Type": "multipart/form-data; boundary=" + edge,
        "User-Agent": "DiscordBot (https://1piecetreasuremap.github.io, 1.0)"})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return json.loads(response.read())
    except urllib.error.HTTPError as error:
        raise BotError("Discord error %s" % error.code)
    except urllib.error.URLError:
        raise BotError("Could not reach Discord.")
