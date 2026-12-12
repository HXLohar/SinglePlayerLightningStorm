"""Create a verified, compressed sibling of a legacy SQLite save."""
from contextlib import closing
from pathlib import Path
import sqlite3
import zlib
from .core import SCHEMA, BLOCK_SIZE, canonical, compact_payload, full_rows, read_session


def compress_save(source):
    source = Path(source).resolve()
    target = source.with_name(source.stem+'.compressed.sqlite')
    read_session(source,metadata_only=True)
    with closing(sqlite3.connect(source.as_uri()+'?mode=ro',uri=True)) as src:
        src.row_factory = sqlite3.Row
        src.execute('BEGIN')
        if src.execute('PRAGMA user_version').fetchone()[0]!=1:
            raise ValueError('Expected a version 1 save')
        session = src.execute('SELECT * FROM session').fetchone()
        target.touch(exist_ok=False)
        try:
            with closing(sqlite3.connect(target)) as dst:
                dst.row_factory = sqlite3.Row
                dst.executescript(SCHEMA)
                columns = [r[1] for r in dst.execute('PRAGMA table_info(session)') if r[1] in session.keys()]
                dst.execute('INSERT INTO session ('+','.join(columns)+') VALUES ('+','.join('?' for _ in columns)+')',
                            [session[k] for k in columns])
                rows = src.execute('SELECT * FROM rounds ORDER BY sequence')
                balance = int(session['starting_balance'])
                seq = 0
                while batch := rows.fetchmany(BLOCK_SIZE):
                    first = seq+1
                    packed = len(batch)==BLOCK_SIZE
                    if packed:
                        data = zlib.compress(canonical([r['payload'] for r in batch]).encode(),6)
                        dst.execute('INSERT INTO blocks VALUES (?,?)',(first,data))
                    for row in batch:
                        seq += 1
                        if row['sequence']!=seq or int(row['balance_before'])!=balance:
                            raise ValueError('Inconsistent ledger')
                        balance += int(row['payout'])-int(row['total_bet'])
                        if balance!=int(row['balance_after']):
                            raise ValueError('Inconsistent balance')
                        values = dict(row)
                        if packed:
                            values['payload'] = compact_payload(row['payload'])
                        dst.execute('INSERT INTO rounds VALUES (:sequence,:request_id,:settled_at,:skipped,:total_bet,:effective_stake,:payout,:balance_before,:balance_after,:payload)',values)
                    saved = dst.execute('SELECT * FROM rounds WHERE sequence>=? ORDER BY sequence',(first,))
                    if [dict(r) for r in full_rows(dst,saved)] != [dict(r) for r in batch]:
                        raise ValueError('Round verification failed')
                if balance!=int(session['balance']):
                    raise ValueError('Inconsistent final balance')
                dst.commit()
            return target
        except BaseException:
            target.unlink(missing_ok=True)
            raise


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('save',type=Path)
    print(compress_save(parser.parse_args().save))
