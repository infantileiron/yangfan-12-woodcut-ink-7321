import hashlib


def run_idempotency_key(dataset_id, parameter):
    """同一份试印册（数据版本 + 尾部比例）的确定性幂等键。

    两名印工同时提交同一份试印册时落在同一键上，数据库唯一索引
    保证只产生一张准入证；失败重试复用同一行，不新增计算单。
    """
    payload = f"{dataset_id}|{round(float(parameter), 6)}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()
