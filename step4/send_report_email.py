import os
import ssl
import smtplib
import mimetypes
from datetime import datetime
from email.message import EmailMessage
from typing import List, Tuple

from email_config import (
    SMTP_HOST,
    SMTP_PORT,
    SMTP_USER,
    SMTP_PASSWORD,
    FROM_EMAIL,
    TO_EMAIL,
    SOURCE_TYPE,
    TARGET_DIR,
    TARGET_TXT_NAME,
    EXTRA_ATTACH_NAMES,
    IMAGE_EXTS,
    SUBJECT_PREFIX,
)


def read_text_file(path: str) -> str:
    """Read txt with several common encodings."""
    for enc in ("utf-8", "utf-8-sig", "gb18030", "gbk"):
        try:
            with open(path, "r", encoding=enc) as f:
                return f.read()
        except UnicodeDecodeError:
            continue
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        return f.read()


def collect_image_paths(folder: str) -> list[str]:
    files = []
    for root, _, names in os.walk(folder):
        for name in names:
            full = os.path.join(root, name)
            if not os.path.isfile(full):
                continue
            ext = os.path.splitext(name)[1].lower()
            if ext in IMAGE_EXTS:
                files.append(full)
    files.sort()
    return files


def iter_additional_names() -> List[str]:
    return [name.strip() for name in EXTRA_ATTACH_NAMES if isinstance(name, str) and name.strip()]


def load_from_local() -> Tuple[str, List[Tuple[str, bytes, str, str]]]:
    if not os.path.isdir(TARGET_DIR):
        raise FileNotFoundError(f"Folder not found: {TARGET_DIR}")

    txt_path = os.path.join(TARGET_DIR, TARGET_TXT_NAME)
    if not os.path.isfile(txt_path):
        raise FileNotFoundError(f"TXT file not found: {txt_path}")

    text_content = read_text_file(txt_path)
    image_paths = collect_image_paths(TARGET_DIR)
    image_items: List[Tuple[str, bytes, str, str]] = []

    for image_path in image_paths:
        ctype, _ = mimetypes.guess_type(image_path)
        if ctype is None:
            maintype, subtype = "application", "octet-stream"
        else:
            maintype, subtype = ctype.split("/", 1)

        with open(image_path, "rb") as f:
            data = f.read()

        image_items.append((os.path.basename(image_path), data, maintype, subtype))

    attached_names = {item[0] for item in image_items}
    for name in iter_additional_names():
        extra_path = os.path.join(TARGET_DIR, name)
        if not os.path.isfile(extra_path):
            raise FileNotFoundError(f"Additional attachment file not found: {extra_path}")

        with open(extra_path, "rb") as f:
            data = f.read()

        filename = os.path.basename(extra_path)
        if filename in attached_names:
            continue

        ctype, _ = mimetypes.guess_type(filename)
        if ctype is None:
            maintype, subtype = "application", "octet-stream"
        else:
            maintype, subtype = ctype.split("/", 1)

        image_items.append((filename, data, maintype, subtype))
        attached_names.add(filename)

    return text_content, image_items


def build_email(text_content: str, image_items: List[Tuple[str, bytes, str, str]]) -> EmailMessage:
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    msg = EmailMessage()
    msg["Subject"] = f"{SUBJECT_PREFIX} - {now}"
    msg["From"] = FROM_EMAIL
    msg["To"] = TO_EMAIL

    body = (
        "This email is generated automatically.\n\n"
        "===== TXT Content Start =====\n"
        f"{text_content}\n"
        "===== TXT Content End =====\n\n"
        f"Attached files: {len(image_items)}"
    )
    msg.set_content(body)

    for filename, data, maintype, subtype in image_items:
        msg.add_attachment(
            data,
            maintype=maintype,
            subtype=subtype,
            filename=filename,
        )

    return msg


def main() -> None:
    source = SOURCE_TYPE.strip().lower()
    if source != "local":
        raise ValueError("SOURCE_TYPE must be 'local'")
    text_content, image_items = load_from_local()

    msg = build_email(text_content, image_items)

    context = ssl.create_default_context()
    with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, context=context, timeout=30) as server:
        server.login(SMTP_USER, SMTP_PASSWORD)
        server.send_message(msg)

    print("Email sent successfully.")
    print(f"Source mode: {source}")
    print(f"Images attached: {len(image_items)}")


if __name__ == "__main__":
    main()
