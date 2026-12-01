"""AI-generated: small curated demo; synopses are original sample descriptions.

No TMDB scores, provider availability or exact release dates are invented.
IDs and promotional poster paths are provided to connect these real films later.
"""
from .db import connect, upsert_movie

# id, title, year, genres, original language, original synopsis, TMDB poster path
SAMPLE = [
(27205,'Inception',2010,'Science Fiction|Thriller','en','A specialist who enters dreams accepts a dangerous assignment: planting an idea. A team navigates layered dream worlds while his unresolved memories threaten the mission.','/oYuLEt3zVCKq57qu2F8dT7NIa6f.jpg'),
(157336,'Interstellar',2014,'Science Fiction|Adventure|Drama','en','With Earth becoming uninhabitable, a former pilot travels through a wormhole in search of a future for humanity. Time and distance test the bond between a father and his daughter.','/gEU2QniE6E77NI6lCU6MxlNBvIx2.jpg'),
(129,'Spirited Away',2001,'Animation|Fantasy|Adventure','ja','A girl enters a mysterious spirit world after her parents are transformed. Working in a bathhouse, she learns courage and compassion while trying to bring her family home.','/39wmItIWsg5sZMyRUHLkWBcuVCM.jpg'),
(550,'Fight Club',1999,'Drama|Thriller','en','An isolated office worker finds an escape in underground fights. His friendship with a charismatic stranger grows into a movement that threatens to consume his identity.','/pB8BM7pdSp6B6Ih7QZ4DrQ3PmJK.jpg'),
(680,'Pulp Fiction',1994,'Crime|Drama','en','The paths of hitmen, a boxer and small-time criminals cross in Los Angeles. Interwoven stories turn ordinary conversations into moments of danger and unexpected consequence.','/d5iIlFn5s0ImszYzBPb8JPIfbXD.jpg'),
(13,'Forrest Gump',1994,'Drama|Romance','en','A kind-hearted man experiences decades of American history while holding on to his childhood friendships. His extraordinary journey remains rooted in love and loyalty.','/arw2vcBveWOVZr6pxd9XTd1TdQa.jpg'),
(278,'The Shawshank Redemption',1994,'Drama|Crime','en','An imprisoned banker builds a lasting friendship behind bars. Over many years, quiet resilience and an enduring belief in freedom transform life inside the prison.','/9cqNxx0GxF0bflZmeSMuL5tnGzr.jpg'),
(238,'The Godfather',1972,'Crime|Drama','en','The reluctant son of a powerful crime family is drawn into its affairs. His choices reveal the cost of loyalty, ambition and inherited power.','/3bhkrj58Vtu7enYsRolD1fZdja1.jpg'),
(155,'The Dark Knight',2008,'Action|Crime|Drama','en','A masked protector faces an adversary who uses chaos to test a city and its ideals. Public trust and personal sacrifice become central to a struggle over justice.','/qJ2tW6WMUDux911r6m7haRef0WH.jpg'),
(603,'The Matrix',1999,'Science Fiction|Action','en','A programmer discovers that ordinary life conceals an artificial reality. Joining a resistance movement, he must decide what freedom means and whether he can change the system.','/f89U3ADr1oiB1s9GkdPOEpXUk5H.jpg'),
(120,'The Lord of the Rings: The Fellowship of the Ring',2001,'Adventure|Fantasy','en','A young hobbit inherits a dangerous ring and sets out with a fellowship to destroy it. Friendship and courage are tested as a dark power pursues them across Middle-earth.','/6oom5QYQ2yQTMJIbnvbkBL9cHo6.jpg'),
(122,'The Lord of the Rings: The Return of the King',2003,'Adventure|Fantasy','en','As armies gather for a final battle, two hobbits approach the heart of the enemy realm. Their companions face impossible odds to give the ring-bearer a chance.','/rCzpDGLbOoPwLjy3OAm5NUPOTrC.jpg'),
(11,'Star Wars',1977,'Science Fiction|Adventure','en','A farm boy joins a rebellion against a galactic empire. A rescued princess, an unlikely crew and a mysterious spiritual tradition draw him into a much larger conflict.','/6FfCtAuVAW8XJjZ7eWeLibRLWTw.jpg'),
(862,'Toy Story',1995,'Animation|Family|Comedy','en','A cowboy toy feels threatened when a new space ranger becomes his owner’s favorite. Separated from home, the rivals must cooperate to return to the child who loves them.','/uXDfjJbdP4ijW5hWSBrPrlKpxab.jpg'),
(10681,'WALL·E',2008,'Animation|Science Fiction|Romance','en','A lonely robot cleans an abandoned Earth until a visitor from space changes his routine. Their journey connects an unlikely romance with humanity’s chance to return home.','/hbhFnRzzg6ZDmm8YAmxBnQpQIPh.jpg'),
(194,'Amélie',2001,'Romance|Comedy','fr','A shy Parisian waitress secretly improves the lives of people around her. Her imaginative acts of kindness gradually challenge her to pursue a connection of her own.',''),
(105,'Back to the Future',1985,'Science Fiction|Adventure|Comedy','en','A teenager travels into the past in an eccentric inventor’s car. After disrupting his parents’ first meeting, he must restore their future and find a way home.',''),
(329,'Jurassic Park',1993,'Adventure|Science Fiction|Thriller','en','Visitors inspect an island park populated by cloned dinosaurs. When its control systems fail, scientific wonder becomes a desperate struggle to survive.',''),
(424,'Schindler’s List',1993,'Drama|History|War','en','A businessman in occupied Poland witnesses the persecution of Jewish people and uses his factory to protect lives. The story follows the transformation of profit-seeking into moral responsibility.',''),
(807,'Se7en',1995,'Crime|Mystery|Thriller','en','Two detectives investigate a series of murders organized around the seven deadly sins. Their pursuit leads into an increasingly disturbing confrontation with a calculated killer.',''),
(77,'Memento',2000,'Mystery|Thriller','en','A man who cannot form new memories investigates his wife’s death using notes and tattoos. His search raises questions about evidence, manipulation and the stories he tells himself.',''),
(1124,'The Prestige',2006,'Drama|Mystery|Science Fiction','en','Two stage magicians become consumed by professional rivalry. Their escalating efforts to outdo each other turn illusion, sacrifice and secrecy into an obsession.',''),
(244786,'Whiplash',2014,'Drama|Music','en','An ambitious young drummer trains under a demanding teacher. The pursuit of artistic excellence pushes both student and mentor toward destructive extremes.',''),
(313369,'La La Land',2016,'Romance|Music|Drama','en','An aspiring actress and a jazz pianist fall in love in Los Angeles. Their relationship evolves as creative ambitions offer opportunities and pull their lives in different directions.',''),
(391713,'Lady Bird',2017,'Drama|Comedy','en','A teenager in Sacramento longs for independence and a life elsewhere. Her final school year reveals the complicated love between mother and daughter.',''),
(37165,'The Truman Show',1998,'Drama|Comedy|Science Fiction','en','An ordinary man starts noticing inconsistencies in his seemingly perfect town. His search for the truth challenges a world designed to control every part of his life.',''),
(372058,'Your Name',2016,'Animation|Romance|Fantasy','ja','Two teenagers living far apart mysteriously exchange bodies. Their attempts to understand the connection lead to a race across time and a threatened community.',''),
(12477,'Grave of the Fireflies',1988,'Animation|Drama|War','ja','Two siblings struggle to survive during the closing months of war in Japan. Their bond offers tenderness amid loss, hunger and the collapse of everyday life.',''),
(14160,'Up',2009,'Animation|Adventure|Family','en','An elderly widower lifts his house into the sky to fulfill a promise. An unexpected young companion turns his journey into a new chance for friendship and adventure.',''),
(10193,'Toy Story 3',2010,'Animation|Family|Comedy','en','As their owner prepares to leave for college, a group of toys faces an uncertain future. A new home forces them to work together and reconsider what belonging means.',''),
(152601,'Her',2013,'Romance|Science Fiction|Drama','en','A lonely writer develops a relationship with an advanced operating system. Their evolving connection explores intimacy, consciousness and the limits of human expectations.',''),
(329865,'Arrival',2016,'Science Fiction|Drama|Mystery','en','A linguist attempts to communicate with visitors from another world. Learning their language changes her understanding of time and reshapes the meaning of her own memories.',''),
]

def seed(path=None):
    """Insert sample entries once; never overwrite fetched metadata."""
    # Startup calls seed() on each run. Checking the film ID preserves any newer
    # details already fetched for that film.
    with connect(path,write=True) as con:
        for mid,title,year,genres,language,overview,poster in SAMPLE:
            if con.execute('SELECT 1 FROM movies WHERE id=?',(mid,)).fetchone():
                continue
            upsert_movie(dict(id=mid,title=title,year=year,genres=genres,language=language,
                             overview=overview,poster=poster,source='sample'),con)
