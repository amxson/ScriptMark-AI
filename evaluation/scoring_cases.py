"""Hand-labelled answers for comparing scoring methods. Small and self-written: indicative only.

DEV was used to choose method settings (database questions, seen while tuning the baseline).
HELD_OUT uses other subjects, was written and labelled before any method was run on it,
and must never be used to choose thresholds.
Each case: (question key, answer, expected verdict per criterion: 1 = should earn the mark).
"""
QUESTIONS = {
    "pk": ("What is a primary key? Explain its main properties.", 10,
           "A primary key uniquely identifies each row in a table. Its values cannot be null. "
           "It can be a single column or a composite of several columns.",
           [("A primary key uniquely identifies each row in a table.", 4),
            ("A primary key value cannot be null.", 3),
            ("A primary key can be a single column or a combination of columns.", 3)]),
    "fk": ("What is a foreign key?", 5,
           "A foreign key is a column that refers to the primary key of another table. It enforces referential integrity.",
           [("A foreign key refers to the primary key of another table.", 3),
            ("A foreign key enforces referential integrity.", 2)]),
    "ram": ("What is RAM? Describe two of its characteristics.", 6,
            "RAM is the computer's main working memory. It is volatile, so its contents are lost when power is off. "
            "Any location can be accessed directly.",
            [("RAM is the main working memory of the computer.", 2),
             ("RAM is volatile and loses its contents without power.", 2),
             ("Any memory location can be accessed directly.", 2)]),
    "tcp": ("Compare TCP with UDP.", 6,
            "TCP is connection oriented and guarantees that data arrives in order. UDP is connectionless, "
            "does not guarantee delivery and has less overhead.",
            [("TCP establishes a connection before sending data.", 2),
             ("TCP guarantees reliable, ordered delivery.", 2),
             ("UDP does not guarantee delivery.", 2)]),
    "photo": ("Explain photosynthesis.", 6,
              "Photosynthesis is the process by which plants use light energy to make glucose from carbon dioxide "
              "and water, releasing oxygen.",
              [("Plants use light energy to make food.", 2),
               ("Carbon dioxide and water are the raw materials.", 2),
               ("Oxygen is released.", 2)]),
}

DEV = [
    ("pk", "A primary key uniquely identifies each row in a table. Its values cannot be null. It can be one column or several columns combined.", "111"),
    ("pk", "The primary key is used to tell every record apart from the others. It must never be empty.", "110"),
    ("pk", "A primary key can be repeated in many rows and it can be null.", "000"),
    ("pk", "It singles out one tuple in a relation. A value is always required. Sometimes two attributes together form it.", "111"),
    ("pk", "A primary key is important in a database. Every table should have a primary key.", "000"),
    ("pk", "It can consist of multiple columns.", "001"),
    ("pk", "Null values are not allowed in it.", "010"),
    ("pk", "A foreign key refers to the primary key of another table.", "000"),
    ("fk", "A foreign key refers to the primary key of another table. It enforces referential integrity.", "11"),
    ("fk", "It links to the key of a different table so that the references stay valid.", "11"),
    ("fk", "A foreign key is a number that is stored in a table.", "00"),
    ("fk", "It points at the primary key in some other table.", "10"),
]

HELD_OUT = [
    ("ram", "It is where the computer keeps the programs it is running right now. Everything in it disappears when you switch the machine off. The processor can jump straight to any address.", "111"),
    ("ram", "RAM is permanent storage that keeps files after shutdown.", "000"),
    ("ram", "RAM is not volatile, so the data stays even without electricity.", "000"),
    ("ram", "It is temporary memory that needs power to hold data.", "010"),
    ("ram", "RAM is a component found inside most computers.", "000"),
    ("tcp", "Before any data goes, TCP sets up a session between the two ends. It resends lost packets and puts them back in sequence. UDP just fires packets and never checks whether they arrived.", "111"),
    ("tcp", "TCP does not set up a connection and may lose data. UDP guarantees every packet arrives.", "000"),
    ("tcp", "With UDP some datagrams can be lost and nobody is told.", "001"),
    ("tcp", "Both TCP and UDP are protocols used on the internet.", "000"),
    ("tcp", "TCP makes sure everything arrives correctly and in the right order.", "010"),
    ("photo", "Green plants capture sunlight to produce their own food. They take in water and CO2. They give off oxygen as a result.", "111"),
    ("photo", "Plants take in oxygen and release carbon dioxide, without needing any light.", "000"),
    ("photo", "During the process O2 is given out into the air.", "001"),
    ("photo", "Leaves are usually green and flat.", "000"),
    ("photo", "Using energy from the sun, a plant builds sugar.", "100"),
]
