"""History retention excerpt from SalesPilot. Caller manages transactions."""
from datetime import datetime

def record(con, revision, changes):
    con.execute('INSERT INTO history VALUES(?,?,?)',(revision,datetime.now().isoformat(' ',timespec='seconds'),changes))
    con.execute('DELETE FROM history WHERE revision<=?',(revision-50,))
