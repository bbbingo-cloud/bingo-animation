from app.main import Anime, SessionLocal, init_db
from app.bangumi_importer import import_bangumi_animes

KEYWORDS = [
    '动画', '日本动画', 'TV动画', '新番', '热门动画', '经典动画', '剧场版', 'OVA',
    '热血', '治愈', '悬疑', '科幻', '奇幻', '冒险', '日常', '异世界', '音乐', '战斗', '美食', '青春',
    '恋爱', '校园', '搞笑', '运动', '机战', '魔法', '推理', '历史', '励志', '漫画改', '轻小说改', '原创动画',
    '2024动画', '2023动画', '2022动画', '2021动画', '2020动画', '2019动画', '2018动画', '2017动画',
    '2016动画', '2015动画', '2014动画', '2013动画', '2012动画', '2011动画', '2010动画', '2009动画',
    '2008动画', '2007动画', '2006动画', '2005动画', '2004动画', '2003动画', '2002动画', '2001动画', '2000动画'
]

TARGET_TOTAL = 2000
PER_KEYWORD = 80


def main():
    init_db()
    db = SessionLocal()
    try:
        before = db.query(Anime).count()
        print(f'导入前数量: {before}', flush=True)
        total_created = 0
        total_updated = 0
        total_skipped = 0
        all_errors = []
        for keyword in KEYWORDS:
            current = db.query(Anime).count()
            if current >= TARGET_TOTAL:
                break
            result = import_bangumi_animes(
                db=db,
                keywords=[keyword],
                max_items=min(PER_KEYWORD, TARGET_TOTAL - current),
                page_size=20,
                sleep_seconds=0.8,
            )
            total_created += result['created']
            total_updated += result['updated']
            total_skipped += result['skipped']
            all_errors.extend(result['errors'])
            after_keyword = db.query(Anime).count()
            print(f"{keyword}: 新增 {result['created']} 更新 {result['updated']} 跳过 {result['skipped']} 当前总数 {after_keyword}", flush=True)
        print({'created': total_created, 'updated': total_updated, 'skipped': total_skipped, 'errors': all_errors}, flush=True)
        print(f'导入后数量: {db.query(Anime).count()}', flush=True)
    finally:
        db.close()


if __name__ == '__main__':
    main()
