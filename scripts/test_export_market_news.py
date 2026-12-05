"""Marktnachrichten-Export: mehrere Feeds einer Quelle (Financial Times), Originallinks, Teilausfall."""
import io,time,unittest,urllib.error
from unittest import mock
import export_market_news as M

def feed(*items):
    return ('<?xml version="1.0"?><rss version="2.0"><channel><title>FT</title>'+''.join(items)+'</channel></rss>').encode()
def item(uid,title,stamp):
    return f'<item><title>{title}</title><link>https://www.ft.com/content/{uid}?syn-25a6b1a6=1</link><pubDate>{time.strftime("%a, %d %b %Y %H:%M:%S GMT",time.gmtime(stamp))}</pubDate></item>'

class FT(unittest.TestCase):
    def test_sections_merged_original_links_and_partial_failure(self):
        now=time.time();name,urls,via=M.SOURCES['ft']
        self.assertEqual(name,'Financial Times');self.assertEqual(len(urls),3)
        def opener(req,timeout=0):
            u=req.full_url
            if '/markets?' in u: return io.BytesIO(feed(item('a1','Markets story',now-3600),item('b2','Shared story',now-7200)))
            if '/companies?' in u: return io.BytesIO(feed(item('b2','Shared story',now-7200)))
            raise urllib.error.HTTPError(u,503,'x',{},None)
        with mock.patch.object(M.urllib.request,'urlopen',opener):
            key,status=M.retrieve('ft',{},now)
        self.assertIsNone(status['error']);self.assertEqual([a['url'] for a in status['items']],['https://www.ft.com/content/a1?syn-25a6b1a6=1','https://www.ft.com/content/b2?syn-25a6b1a6=1'])
        self.assertEqual(status['items'][0]['publisher'],'Financial Times');self.assertNotIn('rmpwl',str(status))
    def test_all_sections_fail_keeps_recent_old_items_with_reason(self):
        now=time.time();old={'successAt':1,'items':[{'title':'x','url':'https://www.ft.com/content/o','publishedAt':time.strftime('%Y-%m-%dT%H:%M:%S+00:00',time.gmtime(now-3600))}]}
        def opener(req,timeout=0):raise urllib.error.HTTPError(req.full_url,503,'x',{},None)
        with mock.patch.object(M.urllib.request,'urlopen',opener):
            key,status=M.retrieve('ft',old,now)
        self.assertEqual(status['error'],'HTTP 503');self.assertEqual(len(status['items']),1)

class BloombergWSJ(unittest.TestCase):
    def test_four_sections_each_and_same_urls_as_worker(self):
        for key,name,host in (('bloomberg','Bloomberg','https://www.bloomberg.com/feeds/'),('wsj','The Wall Street Journal','https://feeds.content.dowjones.io/public/rss/')):
            n,urls,via=M.SOURCES[key]
            self.assertEqual(n,name);self.assertEqual(len(urls),4);self.assertTrue(all(u.startswith(host) for u in urls))
    def test_original_links_old_items_dropped_failure_without_invented_items(self):
        now=time.time();fmt=lambda t:time.strftime("%a, %d %b %Y %H:%M:%S GMT",time.gmtime(t))
        def opener(req,timeout=0):
            if '/feeds/markets/' in req.full_url:
                return io.BytesIO(feed(f'<item><title>Stocks rise</title><link>https://www.bloomberg.com/news/articles/x</link><pubDate>{fmt(now-600)}</pubDate></item>',
                                       f'<item><title>Old</title><link>https://www.bloomberg.com/news/articles/old</link><pubDate>{fmt(now-8*86400)}</pubDate></item>'))
            raise urllib.error.HTTPError(req.full_url,403,'x',{},None)
        with mock.patch.object(M.urllib.request,'urlopen',opener):
            _,b=M.retrieve('bloomberg',{},now);_,w=M.retrieve('wsj',{},now)
        self.assertIsNone(b['error']);self.assertEqual([a['url'] for a in b['items']],['https://www.bloomberg.com/news/articles/x'])
        self.assertEqual(b['items'][0]['publisher'],'Bloomberg')
        self.assertEqual(w['error'],'HTTP 403');self.assertEqual(w['items'],[])

if __name__=='__main__':unittest.main()

class Welt(unittest.TestCase):
    def test_eigene_datei_und_quellen(self):
        import os,json,tempfile
        self.assertEqual(sorted(M.WORLD_SOURCES),['bbc_world','bloomberg_politics','ft_world','wsj_world'])
        self.assertFalse(set(M.WORLD_SOURCES)&set(M.SOURCES),'getrennt vom Marktfeed')
        now=time.time()
        def opener(req,timeout=0):return io.BytesIO(feed(item('w1','World story',now-600)))
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ,{'NEWS_OUTPUT':d+'/w.json'}), mock.patch.object(M.urllib.request,'urlopen',opener):
            M.main('welt');data=json.load(open(d+'/w.json'))
        self.assertEqual(sorted(data['sources']),sorted(M.WORLD_SOURCES));self.assertEqual(data['sources']['bbc_world']['items'][0]['title'],'World story')

class Regional(unittest.TestCase):
    def test_regionen_und_datei(self):
        import os,json,tempfile
        self.assertEqual(len(M.REGIONAL_SOURCES),8)
        self.assertEqual(sorted({v[2].split(' ·')[0] for v in M.REGIONAL_SOURCES.values()}),['Asien','Europa'])
        self.assertFalse(set(M.REGIONAL_SOURCES)&(set(M.SOURCES)|set(M.WORLD_SOURCES)))
        now=time.time()
        def opener(req,timeout=0):return io.BytesIO(feed(item('r1','Regional story',now-600)))
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ,{'NEWS_OUTPUT':d+'/r.json'}), mock.patch.object(M.urllib.request,'urlopen',opener):
            M.main('regional');data=json.load(open(d+'/r.json'))
        self.assertEqual(sorted(data['sources']),sorted(M.REGIONAL_SOURCES));self.assertTrue(data['sources']['nikkei_asia']['via'].startswith('Asien'))

class Rdf(unittest.TestCase):
    def rdf(self,items):
        return ('<?xml version="1.0"?><rdf:RDF xmlns="http://purl.org/rss/1.0/" xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#" xmlns:dc="http://purl.org/dc/elements/1.1/"><channel rdf:about="x"><title>N</title></channel>'+items+'</rdf:RDF>').encode()
    def test_mit_und_ohne_datum(self):
        now=time.time();iso=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime(now-3600))
        mit='<item rdf:about="a"><title>Mit Datum</title><link>https://dw.com/a</link><dc:date>'+iso+'</dc:date></item>'
        ohne='<item rdf:about="b"><title><![CDATA[Ohne Datum]]></title><link>https://asia.nikkei.com/b</link></item>'
        alt='<item rdf:about="c"><title>Alt</title><link>https://dw.com/c</link><dc:date>2020-01-01T00:00:00Z</dc:date></item>'
        a=M.parse_rss(self.rdf(mit+ohne+alt),'N','Asien · RSS',now)
        self.assertEqual([x['title'] for x in a],['Mit Datum','Ohne Datum']);self.assertIsNone(a[1]['publishedAt'])
        # retrieve: Erfassungszeit als gekennzeichneter Ersatz, beim nächsten Abruf unverändert
        quellen={'n':('Nikkei Asia','https://asia.nikkei.com/rss','Asien · RSS')}
        with mock.patch.object(M.urllib.request,'urlopen',lambda req,timeout=0:io.BytesIO(self.rdf(ohne))):
            _,r1=M.retrieve('n',{},now,quellen);_,r2=M.retrieve('n',r1,now+7200,quellen)
        self.assertEqual(r1['items'][0]['datumErsatz'],'erfasst');self.assertEqual(r2['items'][0]['publishedAt'],r1['items'][0]['publishedAt'],'erster Abruf bleibt maßgeblich')
        with mock.patch.object(M.urllib.request,'urlopen',lambda req,timeout=0:io.BytesIO(self.rdf(ohne))):
            _,r3=M.retrieve('n',r1,now+8*86400,quellen)
        self.assertEqual(r3['items'],[],'nach 7 Tagen weg')

class Anriss(unittest.TestCase):
    """Anrisstext des Verlags (seit 05.12.2026): nur aus dem Feed, gekürzt, nie die wiederholte Schlagzeile."""
    def test_rss_und_rdf(self):
        now=time.time();d=time.strftime("%a, %d %b %Y %H:%M:%S GMT",time.gmtime(now-600))
        raw=feed(f'<item><title>Stocks rise</title><link>https://x.com/a</link><pubDate>{d}</pubDate><description><![CDATA[<p>Indexes gained <b>2%</b> after the Fed &amp; jobs data.</p>]]></description></item>',
                 f'<item><title>Ohne</title><link>https://x.com/b</link><pubDate>{d}</pubDate></item>',
                 f'<item><title>Bitcoin crashes below $42,000</title><link>https://news.google.com/c</link><pubDate>{d}</pubDate><description>&lt;a href="x"&gt;Bitcoin crashes below $42,000&lt;/a&gt;&amp;nbsp;&amp;nbsp;&lt;font&gt;Yahoo Finance&lt;/font&gt;</description></item>',
                 f'<item><title>Lang</title><link>https://x.com/d</link><pubDate>{d}</pubDate><description>{"wort "*200}</description></item>')
        a=M.parse_rss(raw,'Q','via',now)
        self.assertEqual(a[0]['anriss'],'Indexes gained 2% after the Fed & jobs data.')
        self.assertNotIn('anriss',a[1],'kein Anriss im Feed: Feld fehlt statt leer')
        self.assertNotIn('anriss',a[2],'Google-News-Index wiederholt nur die Schlagzeile')
        self.assertLessEqual(len(a[3]['anriss']),M.ANRISS_MAX+2);self.assertTrue(a[3]['anriss'].endswith(' …'))
        rdf=('<?xml version="1.0"?><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#" xmlns="http://purl.org/rss/1.0/" xmlns:dc="http://purl.org/dc/elements/1.1/">'
             '<item><title>DW story</title><link>https://dw.com/x</link><description>Lagarde to head WEF.</description><dc:date>'+time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime(now-60))+'</dc:date></item></rdf:RDF>').encode()
        self.assertEqual(M.parse_rss(rdf,'DW','via',now)[0]['anriss'],'Lagarde to head WEF.')
