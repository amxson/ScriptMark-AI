"""Fresh test set, written and labelled before the second round of scoring experiments.

Six answer types per question. Labels say which criteria a human marker would award; the expected mark
is the sum of those weights. Written by the development assistant, not by instructors: indicative only.
Never use these to choose thresholds, features or models.
"""
TYPES = ("correct", "paraphrase", "partial", "irrelevant", "stuffing", "contradictory")

QUESTIONS = {
    "dns": ("What is DNS and why is it needed?", 6,
            "DNS is the Domain Name System. It translates domain names into IP addresses, so people can use "
            "memorable names instead of numbers. It is a distributed hierarchical database.",
            [("DNS translates domain names into IP addresses.", 3),
             ("It lets people use names that are easier to remember than numbers.", 2),
             ("DNS is a distributed hierarchical system.", 1)]),
    "enc": ("Explain encapsulation in object-oriented programming.", 6,
            "Encapsulation bundles data and the methods that work on it inside a class. It hides internal state, "
            "which can only be accessed through a public interface.",
            [("Encapsulation bundles data and methods together in a class.", 2),
             ("The internal state is hidden from outside code.", 2),
             ("The data is accessed through public methods.", 2)]),
    "dead": ("What is a deadlock?", 5,
             "A deadlock is a situation where two or more processes are blocked forever, each holding a resource "
             "and waiting for a resource held by another.",
             [("Processes are blocked and cannot continue.", 2),
              ("Each process holds a resource while waiting for one held by another.", 3)]),
    "unit": ("What is unit testing?", 5,
             "Unit testing checks individual functions or components in isolation. The tests are usually automated "
             "and help find defects early.",
             [("Unit testing checks individual components in isolation.", 3),
              ("It helps find defects early.", 2)]),
    "comp": ("What does a compiler do?", 5,
             "A compiler translates the whole source program into machine code before it runs, and reports errors "
             "found during translation.",
             [("A compiler translates source code into machine code.", 3),
              ("The translation happens before the program runs.", 2)]),
}

# key: answers in TYPES order, each (text, verdicts)
ANSWERS = {
    "dns": [
        ("DNS translates domain names into IP addresses. It lets people remember names instead of numbers. It is a distributed hierarchical system.", "111"),
        ("It is the internet's phone book: you type a website's name and it finds the numeric address of the server. Humans recall words far better than digits. The job is shared across many servers arranged in levels.", "111"),
        ("It turns a web address like example.com into the numbers computers use.", "100"),
        ("A firewall blocks unwanted traffic from entering a private network.", "000"),
        ("DNS domain names IP addresses system distributed hierarchical names numbers.", "000"),
        ("DNS does not translate names into addresses. It is a single central computer that makes names harder to remember.", "000"),
    ],
    "enc": [
        ("Encapsulation bundles data and methods together in a class. The internal state is hidden from outside code and accessed through public methods.", "111"),
        ("A class keeps its variables and the functions that use them in one place. Other parts of the program cannot touch those variables directly. They have to go through the functions the class offers.", "111"),
        ("It means putting the fields and the functions together in one unit.", "100"),
        ("Inheritance lets one class reuse the code of another class.", "000"),
        ("Encapsulation class data methods public private state object encapsulation.", "000"),
        ("Encapsulation keeps data and methods apart and leaves all internal state open for any code to change.", "000"),
    ],
    "dead": [
        ("Processes are blocked and cannot continue because each holds a resource while waiting for one held by another.", "11"),
        ("Two programs get stuck for good. The first keeps something the second needs and will not let go until it gets what the second is keeping.", "11"),
        ("It is when a system freezes and the processes stop making progress.", "10"),
        ("A semaphore is a variable used to count available resources.", "00"),
        ("Deadlock process resource waiting holding blocked deadlock.", "00"),
        ("In a deadlock the processes keep running normally and nobody ever waits for a resource.", "00"),
    ],
    "unit": [
        ("Unit testing checks individual components in isolation and helps find defects early.", "11"),
        ("You try out each small piece of code by itself, apart from the rest. Bugs get caught soon, while they are still cheap to fix.", "11"),
        ("It is testing one function on its own.", "10"),
        ("Deployment means releasing the software to the users.", "00"),
        ("Unit testing unit test components defects isolation early software.", "00"),
        ("Unit testing only checks the whole system after release and cannot find defects early.", "00"),
    ],
    "comp": [
        ("A compiler translates source code into machine code before the program runs.", "11"),
        ("It converts what the programmer wrote into instructions the processor understands. All of this is finished ahead of execution.", "11"),
        ("It changes high level code into binary.", "10"),
        ("An operating system manages files and memory.", "00"),
        ("Compiler source code machine program translation runs compiler.", "00"),
        ("A compiler never produces machine code; it executes the source line by line while the program runs.", "00"),
    ],
}

TEST = [(key, text, verdicts, TYPES[i]) for key, answers in ANSWERS.items() for i, (text, verdicts) in enumerate(answers)]
